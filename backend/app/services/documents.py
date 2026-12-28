"""Document processing pipeline.

    file -> validate -> extract text -> detect chapters -> chunk
         -> store chunks -> embed into pgvector -> mark book ready

Runs as a background task so uploads never block the API response, and the
book stays in `processing` state until every stage actually finishes.
"""

from __future__ import annotations

import asyncio
import logging
import re
from typing import Any, Optional

from sqlalchemy import func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import SessionLocal
from app.models.book import Book, BookChapter, DocumentChunk
from app.services.ai import get_provider
from app.services.ai.base import AIError
from app.services.rag import embed_chunks

logger = logging.getLogger(__name__)

CHUNK_SIZE = 1200
CHUNK_OVERLAP = 200
MIN_CHAPTER_CHARS = 400

CHAPTER_PATTERNS = [
    re.compile(r"^\s*(chapter|chap\.|part|section|lesson)\s+([0-9IVXLC]+|[A-Za-z]+)\b[.\s:—-]*(.*)$", re.I | re.M),
    re.compile(r"^\s*([0-9]{1,2})[.)]\s+([A-Z][^\n]{2,80})$", re.M),
    re.compile(r"^\s*(#{1,3})\s+(.{2,80})$", re.M),
]


# --------------------------------------------------------------------- extract
def extract_pdf(file_bytes: bytes) -> tuple[list[tuple[str, str]], dict]:
    """Return ([(page_label, text)], metadata) for a PDF."""
    from pypdf import PdfReader
    import io

    reader = PdfReader(io.BytesIO(file_bytes))
    pages: list[tuple[str, str]] = []
    for i, page in enumerate(reader.pages, start=1):
        try:
            txt = page.extract_text() or ""
        except Exception:
            txt = ""
        pages.append((f"Page {i}", txt))

    meta = {}
    info = reader.metadata
    if info:
        meta = {
            "title": (info.title or "").strip() or None,
            "author": (info.author or "").strip() or None,
            "subject": (info.subject or "").strip() or None,
        }
    meta["page_count"] = len(reader.pages)
    return pages, meta


def extract_epub(file_bytes: bytes) -> tuple[list[tuple[str, str]], dict]:
    """Return ([(chapter_title, html)], metadata) for an EPUB."""
    import io
    from ebooklib import epub, item

    book = epub.read_epub(io.BytesIO(file_bytes), {"ignore_ncx": True})
    meta: dict[str, Any] = {}
    titles = book.get_metadata("DC", "title")
    if titles:
        meta["title"] = titles[0][0]
    authors = book.get_metadata("DC", "creator")
    if authors:
        meta["author"] = authors[0][0]
    langs = book.get_metadata("DC", "language")
    if langs:
        meta["language"] = langs[0][0]

    chapters: list[tuple[str, str]] = []
    for item_ in book.get_items():
        if item_.get_type() != item.ITEM_DOCUMENT:
            continue
        raw = item_.get_content().decode("utf-8", errors="ignore")
        text = _html_to_text(raw)
        if len(text.strip()) < 80:
            continue
        title = _first_heading(raw) or item_.get_name().rsplit("/", 1)[-1]
        chapters.append((title, text))

    meta["page_count"] = len(chapters)
    return chapters, meta


def _html_to_text(html: str) -> str:
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "nav", "footer", "head"]):
        tag.decompose()
    text = soup.get_text("\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _first_heading(html: str) -> Optional[str]:
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html, "html.parser")
    h = soup.find(["h1", "h2", "h3", "title"])
    return h.get_text(strip=True) if h else None


# ------------------------------------------------------------------ chaptering
def split_into_chapters(pages: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """Detect chapter boundaries in flat text; fall back to size-based parts."""
    combined = "\n\n".join(f"@@{label}@@\n{body}" for label, body in pages)

    boundaries: list[tuple[int, str]] = []
    for pattern in CHAPTER_PATTERNS:
        for m in pattern.finditer(combined):
            title = (m.group(0) or "").strip().split("\n")[0][:120]
            if title and (not boundaries or boundaries[-1][0] != m.start()):
                boundaries.append((m.start(), title))
        if len(boundaries) >= 3:
            break

    boundaries.sort(key=lambda x: x[0])
    # drop duplicates / near-identical positions
    cleaned: list[tuple[int, str]] = []
    for pos, title in boundaries:
        if cleaned and pos - cleaned[-1][0] < 200:
            continue
        cleaned.append((pos, title))

    chapters: list[tuple[str, str]] = []
    if len(cleaned) >= 3:
        for i, (pos, title) in enumerate(cleaned):
            end = cleaned[i + 1][0] if i + 1 < len(cleaned) else len(combined)
            body = combined[pos:end].replace(f"@@{title}@@", "").strip()
            body = re.sub(r"^@@[^@]+@@\s*", "", body).strip()
            if len(body) >= MIN_CHAPTER_CHARS:
                chapters.append((title, body))

    if len(chapters) < 2:
        chapters = _split_by_size(combined, pages)

    # Strip internal page markers (@@Page 1@@) so they never reach the
    # reader, chunks, or citation snippets.
    cleaned_chapters = [
        (title, re.sub(r"@@[^@]*@@", "", body).strip()) for title, body in chapters
    ]
    cleaned_chapters = [(t, b) for t, b in cleaned_chapters if len(b) >= 40]
    if cleaned_chapters:
        return cleaned_chapters
    return [("Full text", re.sub(r"@@[^@]*@@", "", combined).strip())]


def _split_by_size(
    combined: str, pages: list[tuple[str, str]]
) -> list[tuple[str, str]]:
    """No chapter markers found: split on paragraph gaps into readable parts."""
    target = max(6000, len(combined) // 12)
    parts: list[str] = []
    current = ""
    for para in re.split(r"\n\s*\n", combined):
        if len(current) + len(para) > target and current:
            parts.append(current.strip())
            current = para
        else:
            current = f"{current}\n\n{para}" if current else para
    if current.strip():
        parts.append(current.strip())

    out = []
    for i, part in enumerate(parts, start=1):
        if len(part) >= MIN_CHAPTER_CHARS:
            out.append((f"Part {i}", part))
    return out


# --------------------------------------------------------------------- chunking
def chunk_text(text: str, size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> list[str]:
    """Sentence-aware sliding window chunking."""
    text = (text or "").strip()
    if not text:
        return []
    if len(text) <= size:
        return [text]

    sentences = re.split(r"(?<=[.!?।])\s+|\n{2,}", text)
    chunks, current = [], ""

    for sent in sentences:
        sent = sent.strip()
        if not sent:
            continue
        if len(current) + len(sent) + 1 > size and current:
            chunks.append(current.strip())
            tail = current[-overlap:] if overlap else ""
            current = f"{tail} {sent}".strip() if tail else sent
        else:
            current = f"{current} {sent}" if current else sent
    if current.strip():
        chunks.append(current.strip())

    return [c for c in chunks if len(c) > 40]


# ------------------------------------------------------------------- pipeline
async def _extract_and_chunk(db: AsyncSession, book: Book) -> int:
    """Extract text, detect chapters, store chapters + chunks.

    Returns the chapter count. Embedding is a separate stage so serverless
    deployments can slice it across requests.
    """
    await _set_stage(db, book, "reading_file", "Reading the uploaded file")
    data, meta = await asyncio.to_thread(_read_file, book)

    await _set_stage(db, book, "detecting_chapters", "Finding chapters")
    chapters = await asyncio.to_thread(split_into_chapters, data)

    if not chapters:
        raise ValueError("No readable text found in this file")

    title = meta.get("title")
    author = meta.get("author")
    updates: dict[str, Any] = {}
    if title and (not book.title or book.title == book.file_name):
        updates["title"] = title[:500]
    if author and not book.author:
        updates["author"] = author[:300]
    if meta.get("language"):
        updates["language"] = str(meta["language"])[:10]
    if meta.get("page_count"):
        updates["page_count"] = int(meta["page_count"])
    if updates:
        await db.execute(update(Book).where(Book.id == book.id).values(**updates))
        await db.commit()
        await db.refresh(book)

    await _set_stage(db, book, "creating_chapters", "Building the table of contents")
    for old in (
        await db.execute(select(BookChapter).where(BookChapter.book_id == book.id))
    ).scalars():
        await db.delete(old)
    await db.commit()

    chapter_objs: list[BookChapter] = []
    for position, (ch_title, ch_body) in enumerate(chapters, start=1):
        obj = BookChapter(
            book_id=book.id,
            position=position,
            title=ch_title[:500],
            content=ch_body,
            char_count=len(ch_body),
        )
        db.add(obj)
        chapter_objs.append(obj)
    await db.commit()
    for obj in chapter_objs:
        await db.refresh(obj)

    await _set_stage(db, book, "chunking", "Splitting content for search")
    chunk_rows: list[dict[str, Any]] = []
    for obj in chapter_objs:
        for idx, piece in enumerate(chunk_text(obj.content)):
            chunk_rows.append(
                {
                    "book_id": book.id,
                    "chapter_id": obj.id,
                    "chunk_index": idx,
                    "content": piece,
                    "page_number": obj.page_start,
                }
            )
    db.add_all([DocumentChunk(**row) for row in chunk_rows])
    await db.commit()
    return len(chapter_objs)


async def _embed_slice(db: AsyncSession, book: Book, limit: int = 250) -> tuple[int, int]:
    """Embed up to ``limit`` not-yet-embedded chunks. Returns (done_now, remaining).

    Marks the book ready when nothing remains — or when embedding stores
    nothing (pgvector unavailable), so books never get stuck processing:
    keyword search still grounds answers in that case.
    """
    rows = (
        await db.execute(
            text(
                "SELECT id, content FROM document_chunks "
                "WHERE book_id = :bid AND embedding IS NULL ORDER BY id LIMIT :lim"
            ),
            {"bid": book.id, "lim": limit},
        )
    ).fetchall()
    chunks = [{"id": r[0], "content": r[1]} for r in rows]

    embedded = 0
    if chunks:
        embedded = await embed_chunks(db, book_id=book.id, chunks=chunks)

    remaining = (
        await db.execute(
            text(
                "SELECT count(*) FROM document_chunks "
                "WHERE book_id = :bid AND embedding IS NULL"
            ),
            {"bid": book.id},
        )
    ).scalar_one()

    if remaining == 0 or (chunks and embedded == 0):
        if chunks and embedded == 0:
            logger.warning(
                "Book %s: embedding stored 0 chunks; marking ready (keyword search active)",
                book.id,
            )
        await db.execute(
            update(Book)
            .where(Book.id == book.id)
            .values(status="ready", processing_stage="ready", error_message=None)
        )
        await db.commit()
        return embedded, 0

    total = (
        await db.execute(
            select(func.count(DocumentChunk.id)).where(
                DocumentChunk.book_id == book.id
            )
        )
    ).scalar_one()
    await _set_stage(
        db, book, "embedding", f"Indexing for AI search ({total - remaining}/{total})"
    )
    return embedded, int(remaining)


async def process_book_slice(book_id: int) -> str:
    """Run one bounded slice of the pipeline (serverless-friendly).

    Extracts on first call, then embeds up to 250 chunks per call.
    Returns the book's resulting status.
    """
    async with SessionLocal() as db:
        book = await db.get(Book, book_id)
        if book is None:
            return "missing"
        try:
            chapter_count = (
                await db.execute(
                    select(func.count(BookChapter.id)).where(
                        BookChapter.book_id == book.id
                    )
                )
            ).scalar_one()
            if not chapter_count:
                await _extract_and_chunk(db, book)
            await _embed_slice(db, book)
            await db.refresh(book)
            return book.status
        except Exception as exc:
            logger.exception("Book %s slice processing failed", book_id)
            await db.rollback()
            book = await db.get(Book, book_id)
            if book is not None:
                book.status = "failed"
                book.processing_stage = "failed"
                book.error_message = str(exc)[:1000]
                await db.commit()
            return "failed"


async def process_book(book_id: int) -> None:
    """Full extraction -> chaptering -> chunking -> embedding pipeline."""
    async with SessionLocal() as db:
        book = await db.get(Book, book_id)
        if book is None:
            return

        try:
            await _set_stage(db, book, "reading_file", "Reading the uploaded file")
            data, meta = await asyncio.to_thread(_read_file, book)

            await _set_stage(db, book, "detecting_chapters", "Finding chapters")
            chapters = await asyncio.to_thread(split_into_chapters, data)

            if not chapters:
                raise ValueError("No readable text found in this file")

            title = meta.get("title")
            author = meta.get("author")
            updates: dict[str, Any] = {}
            if title and (not book.title or book.title == book.file_name):
                updates["title"] = title[:500]
            if author and not book.author:
                updates["author"] = author[:300]
            if meta.get("language"):
                updates["language"] = str(meta["language"])[:10]
            if meta.get("page_count"):
                updates["page_count"] = int(meta["page_count"])
            if updates:
                await db.execute(update(Book).where(Book.id == book.id).values(**updates))
                await db.commit()
                await db.refresh(book)

            await _set_stage(db, book, "creating_chapters", "Building the table of contents")
            for old in (
                await db.execute(select(BookChapter).where(BookChapter.book_id == book.id))
            ).scalars():
                await db.delete(old)
            await db.commit()

            chapter_objs: list[BookChapter] = []
            for position, (ch_title, ch_body) in enumerate(chapters, start=1):
                obj = BookChapter(
                    book_id=book.id,
                    position=position,
                    title=ch_title[:500],
                    content=ch_body,
                    char_count=len(ch_body),
                )
                db.add(obj)
                chapter_objs.append(obj)
            await db.commit()
            for obj in chapter_objs:
                await db.refresh(obj)

            await _set_stage(db, book, "chunking", "Splitting content for search")
            chunk_rows: list[dict[str, Any]] = []
            for obj in chapter_objs:
                for idx, piece in enumerate(chunk_text(obj.content)):
                    chunk_rows.append(
                        {
                            "book_id": book.id,
                            "chapter_id": obj.id,
                            "chunk_index": idx,
                            "content": piece,
                            "page_number": obj.page_start,
                        }
                    )
            db.add_all([DocumentChunk(**row) for row in chunk_rows])
            await db.commit()

            chunk_ids = (
                await db.execute(
                    select(DocumentChunk.id).where(DocumentChunk.book_id == book.id)
                )
            ).scalars().all()
            for row, cid in zip(chunk_rows, chunk_ids):
                row["id"] = cid

            await _set_stage(db, book, "embedding", "Indexing for AI search")
            while True:
                _embedded, remaining = await _embed_slice(db, book, limit=250)
                if remaining == 0:
                    break

            book = await db.get(Book, book_id)
            logger.info("Book %s ready (%s chapters)", book.id, len(chapter_objs))

        except Exception as exc:
            logger.exception("Book %s processing failed", book_id)
            await db.rollback()
            book = await db.get(Book, book_id)
            if book is not None:
                book.status = "failed"
                book.processing_stage = "failed"
                book.error_message = str(exc)[:1000]
                await db.commit()


def _read_file(book: Book) -> tuple[list[tuple[str, str]], dict]:
    from pathlib import Path

    from app.services import storage as storage_svc

    if storage_svc.is_sb_path(book.file_path):
        raw = storage_svc.download_bytes_sync(book.file_path)
        is_epub = (book.file_type or "").lower() == "epub"
    else:
        path = Path(book.file_path)
        raw = path.read_bytes()
        is_epub = (book.file_type or "").lower() == "epub" or path.suffix.lower() == ".epub"
    if is_epub:
        return extract_epub(raw)
    return extract_pdf(raw)


async def _set_stage(db: AsyncSession, book: Book, stage: str, label: str) -> None:
    await db.execute(
        update(Book)
        .where(Book.id == book.id)
        .values(processing_stage=f"{stage}:{label}")
    )
    await db.commit()


# ------------------------------------------------------------------ metadata
async def enrich_metadata_with_ai(book_id: int) -> None:
    """Best-effort AI pass for title/author/description when extraction missed them."""
    provider = get_provider()
    if provider.is_mock:
        return

    async with SessionLocal() as db:
        book = await db.get(Book, book_id)
        if book is None or (book.author and book.description):
            return

        chapter = (
            await db.execute(
                select(BookChapter)
                .where(BookChapter.book_id == book_id)
                .order_by(BookChapter.position)
                .limit(1)
            )
        ).scalar_one_or_none()
        if chapter is None:
            return

        prompt = (
            "Read this opening of a book and return JSON only:\n"
            '{"title": "...", "author": "...", "description": "one sentence"}\n'
            'If a value is unknown use null.\n\n'
            f"{chapter.content[:1500]}"
        )
        try:
            res = await provider.chat(
                [
                    {"role": "system", "content": "Return valid JSON only."},
                    {"role": "user", "content": prompt},
                ],
                temperature=0.1,
                max_tokens=300,
                response_format={"type": "json_object"},
            )
            data = json.loads(res.content)
        except (AIError, json.JSONDecodeError) as exc:
            logger.info("Metadata enrichment skipped: %s", exc)
            return

        values = {}
        if not book.title and data.get("title"):
            values["title"] = str(data["title"])[:500]
        if not book.author and data.get("author"):
            values["author"] = str(data["author"])[:300]
        if not book.description and data.get("description"):
            values["description"] = str(data["description"])[:2000]
        if values:
            await db.execute(update(Book).where(Book.id == book_id).values(**values))
            await db.commit()
