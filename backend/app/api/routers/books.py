"""Book library: upload, processing status, chapters, organisation."""

from __future__ import annotations

import logging
import uuid
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.exceptions import (
    NotFoundError,
    TooLargeError,
    UnsupportedTypeError,
    ValidationAppError,
)
from app.core.security import get_current_user
from app.database import get_db
from app.models.book import Bookmark, Book, BookChapter, Highlight, Note
from app.models.reading import ReadingProgress
from app.models.user import User
from app.schemas.book import (
    BookDetail,
    BookOut,
    BookUpdate,
    ChapterContent,
    ChapterOut,
    HighlightIn,
    NoteIn,
)
from app.services import storage as storage_svc
from app.services.documents import (
    enrich_metadata_with_ai,
    process_book,
    process_book_slice,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/books", tags=["books"])

PROCESSING_STAGES = [
    ("pending", "Waiting to start"),
    ("reading_file", "Reading the uploaded file"),
    ("detecting_chapters", "Finding chapters"),
    ("creating_chapters", "Building the table of contents"),
    ("chunking", "Splitting content for search"),
    ("embedding", "Indexing for AI search"),
    ("ready", "Ready to read"),
]


def _stage_label(stage: Optional[str]) -> Optional[str]:
    if not stage:
        return None
    if ":" in stage:
        return stage.split(":", 1)[1]
    return dict(PROCESSING_STAGES).get(stage, stage)


async def _get_owned_book(book_id: int, user: User, db: AsyncSession) -> Book:
    result = await db.execute(
        select(Book).where(Book.id == book_id, Book.user_id == user.id)
    )
    book = result.scalar_one_or_none()
    if book is None:
        raise NotFoundError("Book not found")
    return book


def _to_detail(book: Book, progress: Optional[ReadingProgress], chapter_count: int) -> BookDetail:
    detail = BookDetail.model_validate(book)
    detail.chapter_count = chapter_count
    detail.processing_stage = _stage_label(book.processing_stage) or book.processing_stage
    if progress:
        detail.progress_percent = round(progress.percent_complete, 1)
        detail.current_chapter_id = progress.chapter_id
    return detail


# ------------------------------------------------------------------- upload
@router.post("", response_model=BookDetail, status_code=status.HTTP_201_CREATED)
async def upload_book(
    file: UploadFile = File(...),
    category: Optional[str] = Form(None),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    filename = file.filename or "upload"
    ext = Path(filename).suffix.lower().lstrip(".")

    if ext not in settings.allowed_extensions:
        raise UnsupportedTypeError(
            f"Unsupported file type '.{ext}'. BookMind accepts PDF and EPUB."
        )

    raw = await file.read()
    max_bytes = settings.max_upload_mb * 1024 * 1024
    if len(raw) > max_bytes:
        raise TooLargeError(f"File is larger than {settings.max_upload_mb} MB")
    if not raw:
        raise HTTPException(status_code=400, detail="The uploaded file is empty")

    # Store under a random name so user-supplied names can't traverse paths.
    # Prefer Supabase Storage (survives serverless instances); local fallback.
    stored_name = f"{uuid.uuid4().hex}.{ext}"
    file_path_value: str
    _content_type = "application/pdf" if ext == "pdf" else "application/epub+zip"
    _stored = False
    if storage_svc.configured():
        try:
            file_path_value = await storage_svc.upload_bytes(
                "book-uploads", f"{user.id}/{stored_name}", raw, _content_type
            )
            _stored = True
        except Exception as exc:
            logger.warning("Storage upload failed, falling back to local disk: %s", exc)
    if not _stored:
        dest_dir = Path(settings.upload_dir) / str(user.id)
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / stored_name
        dest.write_bytes(raw)
        file_path_value = str(dest)

    title = Path(filename).stem[:500] or "Untitled"
    book = Book(
        user_id=user.id,
        title=title,
        file_name=filename[:500],
        file_path=file_path_value,
        file_type=ext,
        file_size=len(raw),
        category=category,
        status="pending",
        processing_stage="pending:Waiting to start",
    )
    db.add(book)
    await db.commit()
    await db.refresh(book)

    logger.info("User %s uploaded %s (%s bytes)", user.id, filename, len(raw))

    # Background processing locally; synchronous on serverless (Vercel freezes
    # the function after the response, which would kill background tasks).
    import asyncio
    import os

    if os.getenv("BOOKMIND_SYNC_PROCESSING"):
        # One bounded slice now (extract + first embedding batch); the
        # frontend polling loop drives remaining slices via process-next.
        await process_book_slice(book.id)
        await db.refresh(book)
    else:
        asyncio.create_task(process_book(book.id))
        asyncio.create_task(enrich_metadata_with_ai(book.id))

    return _to_detail(book, None, 0)


# --------------------------------------------------------- chunked uploads
# Files larger than the platform body limit (~4.5 MB on Vercel) arrive in
# parts, then are assembled into Supabase Storage for processing.
_UPLOAD_BUCKET = "book-uploads"
_MAX_PART_BYTES = 4_400_000


def _part_key(user_id: int, book_id: int, index: int) -> str:
    return f"chunks/{user_id}/{book_id}/part-{index:04d}"


@router.post("/uploads/init", status_code=status.HTTP_201_CREATED)
async def init_chunked_upload(
    payload: dict,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    filename = str(payload.get("file_name") or "upload")
    ext = Path(filename).suffix.lower().lstrip(".")
    if ext not in settings.allowed_extensions:
        raise UnsupportedTypeError(
            f"Unsupported file type '.{ext}'. BookMind accepts PDF and EPUB."
        )
    total_chunks = int(payload.get("total_chunks") or 0)
    if total_chunks < 1 or total_chunks > 1000:
        raise ValidationAppError("total_chunks must be between 1 and 1000")
    book = Book(
        user_id=user.id,
        title=Path(filename).stem[:500] or "Untitled",
        file_name=filename[:500],
        file_path="",
        file_type=ext,
        file_size=int(payload.get("total_size") or 0),
        category=payload.get("category"),
        status="uploading",
        processing_stage="uploading:Receiving parts",
        metadata_json={"expected_parts": total_chunks},
    )
    db.add(book)
    await db.commit()
    await db.refresh(book)
    return {"book_id": book.id, "status": book.status}


@router.post("/uploads/{book_id}/parts/{index}")
async def upload_part(
    book_id: int,
    index: int,
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    book = await _get_owned_book(book_id, user, db)
    if book.status != "uploading":
        raise ValidationAppError("Upload session is not active")
    raw = await file.read()
    if len(raw) > _MAX_PART_BYTES:
        raise TooLargeError("Upload part too large; keep parts under 4 MB")
    if storage_svc.configured():
        await storage_svc.upload_bytes(
            _UPLOAD_BUCKET, _part_key(user.id, book.id, index), raw, "application/octet-stream"
        )
    else:
        parts_dir = Path(settings.upload_dir) / "parts" / str(book.id)
        parts_dir.mkdir(parents=True, exist_ok=True)
        (parts_dir / f"part-{index:04d}").write_bytes(raw)
    return {"index": index, "size": len(raw)}


@router.post("/uploads/{book_id}/finalize", response_model=BookDetail)
async def finalize_chunked_upload(
    book_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    book = await _get_owned_book(book_id, user, db)
    if book.status != "uploading":
        raise ValidationAppError("Upload session is not active")
    expected = int((book.metadata_json or {}).get("expected_parts") or 0)
    if expected < 1:
        raise ValidationAppError("Upload has no parts to assemble")
    ext = book.file_type or "pdf"
    content_type = "application/pdf" if ext == "pdf" else "application/epub+zip"
    total_size = 0

    if storage_svc.configured():
        assembled_dir = Path(settings.upload_dir) / "assembled"
        assembled_dir.mkdir(parents=True, exist_ok=True)
        assembled = assembled_dir / f"{book.id}.{ext}"
        with assembled.open("wb") as out:
            for i in range(expected):
                part = await storage_svc.download_bytes(
                    _UPLOAD_BUCKET, _part_key(user.id, book.id, i)
                )
                out.write(part)
                total_size += len(part)
        data = assembled.read_bytes()
        file_path_value = await storage_svc.upload_bytes(
            _UPLOAD_BUCKET, f"{user.id}/{uuid.uuid4().hex}.{ext}", data, content_type
        )
        assembled.unlink(missing_ok=True)
        for i in range(expected):
            await storage_svc.delete_object(_UPLOAD_BUCKET, _part_key(user.id, book.id, i))
    else:
        parts_dir = Path(settings.upload_dir) / "parts" / str(book.id)
        dest_dir = Path(settings.upload_dir) / str(user.id)
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / f"{uuid.uuid4().hex}.{ext}"
        with dest.open("wb") as out:
            for i in range(expected):
                part_path = parts_dir / f"part-{i:04d}"
                if not part_path.exists():
                    raise ValidationAppError(f"Missing upload part {i}")
                data = part_path.read_bytes()
                out.write(data)
                total_size += len(data)
        file_path_value = str(dest)

    book.file_path = file_path_value
    book.file_size = total_size or book.file_size
    book.status = "pending"
    book.processing_stage = "pending:Waiting to start"
    db.add(book)
    await db.commit()
    await db.refresh(book)

    import asyncio
    import os

    if os.getenv("BOOKMIND_SYNC_PROCESSING"):
        await process_book_slice(book.id)
        await db.refresh(book)
    else:
        asyncio.create_task(process_book(book.id))
        asyncio.create_task(enrich_metadata_with_ai(book.id))

    return _to_detail(book, None, 0)


@router.post("/{book_id}/process-next", response_model=BookOut)
async def process_next(
    book_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Run one bounded processing slice (used by the frontend polling loop
    on serverless deployments where background tasks cannot survive)."""
    book = await _get_owned_book(book_id, user, db)
    if book.status in ("pending", "processing"):
        import os
        from datetime import datetime, timedelta, timezone

        updated = book.updated_at
        if updated is not None and updated.tzinfo is None:
            updated = updated.replace(tzinfo=timezone.utc)
        stale = updated is not None and (
            datetime.now(timezone.utc) - updated
        ) > timedelta(minutes=5)
        # Serverless: always slice. Locally the background task owns the job
        # unless it appears stuck (>5 min without an update).
        if os.getenv("BOOKMIND_SYNC_PROCESSING") or stale:
            await process_book_slice(book.id)
            await db.refresh(book)
    return book


# --------------------------------------------------------------------- list
@router.get("", response_model=list[BookOut])
async def list_books(
    q: Optional[str] = None,
    category: Optional[str] = None,
    collection: Optional[str] = None,
    favorites: Optional[bool] = None,
    include_archived: bool = False,
    sort: str = "recent",
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Book).where(Book.user_id == user.id)
    if not include_archived:
        stmt = stmt.where(Book.is_archived.is_(False))
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(Book.title.ilike(like) | Book.author.ilike(like))
    if category:
        stmt = stmt.where(Book.category == category)
    if collection:
        stmt = stmt.where(Book.collection == collection)
    if favorites is not None:
        stmt = stmt.where(Book.is_favorite.is_(favorites))

    if sort == "title":
        stmt = stmt.order_by(Book.title.asc())
    elif sort == "oldest":
        stmt = stmt.order_by(Book.created_at.asc())
    else:
        stmt = stmt.order_by(Book.created_at.desc())

    result = await db.execute(stmt)
    return result.scalars().all()


@router.get("/collections")
async def list_collections(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Book.collection, func.count(Book.id))
        .where(Book.user_id == user.id, Book.collection.is_not(None))
        .group_by(Book.collection)
        .order_by(Book.collection)
    )
    return [{"name": row[0], "count": row[1]} for row in result.all()]


# ------------------------------------------------------------------ detail
@router.get("/{book_id}", response_model=BookDetail)
async def get_book(
    book_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    book = await _get_owned_book(book_id, user, db)
    chapter_count = (
        await db.execute(
            select(func.count(BookChapter.id)).where(BookChapter.book_id == book.id)
        )
    ).scalar_one()
    progress = (
        await db.execute(
            select(ReadingProgress).where(
                ReadingProgress.book_id == book.id, ReadingProgress.user_id == user.id
            )
        )
    ).scalar_one_or_none()
    return _to_detail(book, progress, chapter_count)


@router.patch("/{book_id}", response_model=BookOut)
async def update_book(
    book_id: int,
    payload: BookUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    book = await _get_owned_book(book_id, user, db)
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(book, key, value)
    db.add(book)
    await db.commit()
    await db.refresh(book)
    return book


@router.delete("/{book_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_book(
    book_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    book = await _get_owned_book(book_id, user, db)
    path = Path(book.file_path) if book.file_path else None
    await db.delete(book)  # cascades to chapters, chunks, progress, chat, etc.
    await db.commit()

    if path and path.exists():
        try:
            path.unlink()
        except OSError:
            logger.warning("Could not delete file %s", path)


@router.post("/{book_id}/reprocess", response_model=BookOut)
async def reprocess_book(
    book_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    book = await _get_owned_book(book_id, user, db)
    if book.status == "processing":
        return book
    if not book.file_path or not Path(book.file_path).exists():
        raise NotFoundError("The original file is no longer available")

    book.status = "pending"
    book.processing_stage = "pending:Waiting to start"
    book.error_message = None
    db.add(book)
    await db.commit()
    await db.refresh(book)

    import asyncio

    asyncio.create_task(process_book(book.id))
    return book


# ----------------------------------------------------------------- chapters
@router.get("/{book_id}/chapters", response_model=list[ChapterOut])
async def list_chapters(
    book_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _get_owned_book(book_id, user, db)
    result = await db.execute(
        select(BookChapter)
        .where(BookChapter.book_id == book_id)
        .order_by(BookChapter.position)
    )
    return result.scalars().all()


@router.get("/{book_id}/chapters/{chapter_id}", response_model=ChapterContent)
async def get_chapter(
    book_id: int,
    chapter_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _get_owned_book(book_id, user, db)
    result = await db.execute(
        select(BookChapter).where(
            BookChapter.id == chapter_id, BookChapter.book_id == book_id
        )
    )
    chapter = result.scalar_one_or_none()
    if chapter is None:
        raise NotFoundError("Chapter not found")
    return chapter


# ------------------------------------------------------- bookmarks/highlights/notes
@router.post("/{book_id}/bookmarks")
async def add_bookmark(
    book_id: int,
    payload: dict,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _get_owned_book(book_id, user, db)
    row = Bookmark(
        user_id=user.id,
        book_id=book_id,
        chapter_id=payload.get("chapter_id"),
        label=payload.get("label"),
        char_offset=int(payload.get("char_offset") or 0),
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return {"id": row.id, "label": row.label, "chapter_id": row.chapter_id}


@router.get("/{book_id}/bookmarks")
async def list_bookmarks(
    book_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _get_owned_book(book_id, user, db)
    result = await db.execute(
        select(Bookmark)
        .where(Bookmark.book_id == book_id, Bookmark.user_id == user.id)
        .order_by(Bookmark.created_at.desc())
    )
    return [
        {
            "id": r.id,
            "label": r.label,
            "chapter_id": r.chapter_id,
            "char_offset": r.char_offset,
            "created_at": r.created_at,
        }
        for r in result.scalars()
    ]


@router.delete("/{book_id}/bookmarks/{bookmark_id}", status_code=204)
async def delete_bookmark(
    book_id: int,
    bookmark_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Bookmark).where(
            Bookmark.id == bookmark_id,
            Bookmark.book_id == book_id,
            Bookmark.user_id == user.id,
        )
    )
    row = result.scalar_one_or_none()
    if row is None:
        raise NotFoundError("Bookmark not found")
    await db.delete(row)
    await db.commit()


@router.post("/{book_id}/highlights")
async def add_highlight(
    book_id: int,
    payload: HighlightIn,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _get_owned_book(book_id, user, db)
    row = Highlight(
        user_id=user.id,
        book_id=book_id,
        chapter_id=payload.chapter_id,
        selected_text=payload.selected_text,
        color=payload.color,
        char_start=payload.char_start,
        char_end=payload.char_end,
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return {"id": row.id, "selected_text": row.selected_text, "color": row.color}


@router.get("/{book_id}/highlights")
async def list_highlights(
    book_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _get_owned_book(book_id, user, db)
    result = await db.execute(
        select(Highlight)
        .where(Highlight.book_id == book_id, Highlight.user_id == user.id)
        .order_by(Highlight.created_at.desc())
    )
    return [
        {
            "id": r.id,
            "selected_text": r.selected_text,
            "color": r.color,
            "chapter_id": r.chapter_id,
            "created_at": r.created_at,
        }
        for r in result.scalars()
    ]


@router.post("/{book_id}/notes")
async def add_note(
    book_id: int,
    payload: NoteIn,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _get_owned_book(book_id, user, db)
    row = Note(
        user_id=user.id,
        book_id=book_id,
        chapter_id=payload.chapter_id,
        title=payload.title,
        body=payload.body,
        source=payload.source,
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return {"id": row.id, "title": row.title, "body": row.body, "source": row.source}


@router.get("/{book_id}/notes")
async def list_notes(
    book_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _get_owned_book(book_id, user, db)
    result = await db.execute(
        select(Note)
        .where(Note.book_id == book_id, Note.user_id == user.id)
        .order_by(Note.created_at.desc())
    )
    return [
        {
            "id": r.id,
            "title": r.title,
            "body": r.body,
            "source": r.source,
            "chapter_id": r.chapter_id,
            "created_at": r.created_at,
        }
        for r in result.scalars()
    ]


@router.delete("/{book_id}/notes/{note_id}", status_code=204)
async def delete_note(
    book_id: int,
    note_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Note).where(
            Note.id == note_id, Note.book_id == book_id, Note.user_id == user.id
        )
    )
    row = result.scalar_one_or_none()
    if row is None:
        raise NotFoundError("Note not found")
    await db.delete(row)
    await db.commit()
