"""Retrieval-augmented generation over the user's own books.

Flow:
  1. embed the question  (embeddinggemma-2, query task prefix)
  2. vector search pgvector, scoped to book + owner   (cosine, unit vectors)
  3. build a numbered context with real chapter/page references
  4. ask Sarvam 105B for a grounded answer with inline [n] citations
  5. map citations back to passages; never invent page numbers

If pgvector is unavailable the service degrades to keyword search rather than
silently returning nothing.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
from dataclasses import dataclass, field
from typing import Any, Optional

from sqlalchemy import Select, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.book import Book, BookChapter, DocumentChunk
from app.services.ai import get_provider
from app.services.ai.base import AIError

logger = logging.getLogger(__name__)

TOP_K = 6
MAX_CONTEXT_CHARS = 9000

SYSTEM_PROMPT = """You are BookMind, a careful reading companion answering questions \
STRICTLY from the book passages supplied in the CONTEXT block.

Rules you must follow:
1. Use ONLY information present in CONTEXT. Never use outside knowledge to answer \
about the book's contents.
2. Cite your sources inline using the passage numbers in square brackets, e.g. [1] \
or [2][3]. Every factual claim about the book must carry at least one citation.
3. If the answer is NOT in the CONTEXT, reply exactly: \
"The book doesn't cover this in the passages I can see." then optionally add a short \
general explanation clearly separated under a line starting with "Additional context \
(not from the book):".
4. Never invent page numbers, chapter titles, quotes or citations.
5. Keep answers clear and concise; use plain prose, no markdown headers.
6. Answer in the same language the question was asked in, unless asked otherwise."""

ANSWER_SPLIT = "Additional context (not from the book):"


@dataclass
class Passage:
    chunk_id: int
    chapter_id: Optional[int]
    chapter_title: str
    page: Optional[int]
    content: str
    score: float = 0.0
    index: int = 0


@dataclass
class RagAnswer:
    answer: str
    citations: list[dict[str, Any]] = field(default_factory=list)
    source: str = "book"  # book | additional | none
    model: str = ""
    is_mock: bool = False
    retrieved: int = 0


class RagService:
    """Vector + keyword retrieval and grounded answering."""

    def __init__(self, db: AsyncSession):
        self.db = db
        self.provider = get_provider()

    # ------------------------------------------------------------- retrieval
    async def retrieve(
        self,
        *,
        user_id: int,
        book_id: int,
        query: str,
        chapter_id: Optional[int] = None,
        top_k: int = TOP_K,
    ) -> list[Passage]:
        # Ownership check first - users can never reach another user's book.
        book = await self.db.execute(
            select(Book).where(Book.id == book_id, Book.user_id == user_id)
        )
        if book.scalar_one_or_none() is None:
            return []

        passages = await self._vector_search(
            book_id=book_id, query=query, chapter_id=chapter_id, top_k=top_k
        )
        if not passages:
            passages = await self._keyword_search(
                book_id=book_id, query=query, chapter_id=chapter_id, top_k=top_k
            )
        for i, p in enumerate(passages, start=1):
            p.index = i
        return passages

    async def _vector_search(
        self,
        *,
        book_id: int,
        query: str,
        chapter_id: Optional[int],
        top_k: int,
    ) -> list[Passage]:
        try:
            emb = await self.provider.embed([query], prefix="query")
            if not emb.vectors:
                return []
            vector = emb.vectors[0]
        except AIError as exc:
            logger.warning("Embedding failed, falling back to keyword search: %s", exc)
            return []
        except Exception as exc:  # pragma: no cover
            logger.warning("Embedding error: %s", exc)
            return []

        vec_literal = "[" + ",".join(f"{v:.6f}" for v in vector) + "]"
        sql = """
            SELECT c.id AS chunk_id, c.chapter_id, c.content, c.page_number,
                   ch.title AS chapter_title,
                   1 - (c.embedding <=> CAST(:vec AS vector)) AS score
            FROM document_chunks c
            LEFT JOIN book_chapters ch ON ch.id = c.chapter_id
            WHERE c.book_id = :book_id AND c.embedding IS NOT NULL
        """
        params: dict[str, Any] = {"vec": vec_literal, "book_id": book_id}
        if chapter_id:
            sql += " AND c.chapter_id = :chapter_id"
            params["chapter_id"] = chapter_id
        sql += " ORDER BY c.embedding <=> CAST(:vec AS vector) LIMIT :top_k"
        params["top_k"] = top_k

        try:
            # SAVEPOINT: a failed vector query (e.g. embedding column not yet
            # created) must not poison the caller's outer transaction.
            async with self.db.begin_nested():
                result = await self.db.execute(text(sql), params)
                rows = result.fetchall()
        except Exception as exc:
            # pgvector extension missing -> degrade to keyword search
            logger.info("Vector search unavailable (%s); using keyword search", exc)
            return []

        return [
            Passage(
                chunk_id=r.chunk_id,
                chapter_id=r.chapter_id,
                chapter_title=r.chapter_title or "Untitled chapter",
                page=r.page_number,
                content=r.content,
                score=float(r.score or 0.0),
            )
            for r in rows
            if r.content
        ]

    async def _keyword_search(
        self,
        *,
        book_id: int,
        query: str,
        chapter_id: Optional[int],
        top_k: int,
    ) -> list[Passage]:
        terms = [t for t in re.findall(r"[a-zA-Z0-9]{3,}", query)][:12]
        if not terms:
            return []

        stmt: Select = (
            select(
                DocumentChunk.id,
                DocumentChunk.chapter_id,
                DocumentChunk.content,
                DocumentChunk.page_number,
                BookChapter.title,
            )
            .join(BookChapter, BookChapter.id == DocumentChunk.chapter_id, isouter=True)
            .where(DocumentChunk.book_id == book_id)
        )
        if chapter_id:
            stmt = stmt.where(DocumentChunk.chapter_id == chapter_id)

        # rank by how many distinct query terms appear in the chunk
        rank = 0
        for term in terms:
            rank = rank + func.cast(
                func.position(func.lower(term) > func.lower(DocumentChunk.content)) > 0,
                DocumentChunk.id.type,
            )
        stmt = stmt.order_by(rank.desc()).limit(top_k)

        try:
            async with self.db.begin_nested():
                rows = (await self.db.execute(stmt)).fetchall()
        except Exception as exc:
            logger.warning("Keyword search failed: %s", exc)
            return []

        return [
            Passage(
                chunk_id=r[0],
                chapter_id=r[1],
                chapter_title=r[4] or "Untitled chapter",
                page=r[3],
                content=r[2],
                score=1.0,
            )
            for r in rows
            if r[2]
        ]

    # -------------------------------------------------------------- answering
    async def answer(
        self,
        *,
        user_id: int,
        book_id: int,
        question: str,
        chapter_id: Optional[int] = None,
        history: Optional[list[dict[str, str]]] = None,
        extra_instruction: str = "",
    ) -> RagAnswer:
        passages = await self.retrieve(
            user_id=user_id,
            book_id=book_id,
            query=question,
            chapter_id=chapter_id,
        )

        if not passages:
            return RagAnswer(
                answer=(
                    "I couldn't find anything in this book related to that question. "
                    "Try rephrasing, or pick a different chapter."
                ),
                source="none",
                retrieved=0,
            )

        context = self._build_context(passages)
        system = SYSTEM_PROMPT
        if extra_instruction:
            system += f"\n\nAdditional instruction: {extra_instruction}"

        messages: list[dict[str, str]] = [{"role": "system", "content": system}]
        for m in (history or [])[-6:]:
            if m.get("role") in ("user", "assistant") and m.get("content"):
                messages.append({"role": m["role"], "content": m["content"][:2000]})
        messages.append(
            {
                "role": "user",
                "content": f"CONTEXT\n{context}\n\nQUESTION\n{question}",
            }
        )

        try:
            result = await self.provider.chat(messages, temperature=0.2, max_tokens=2000)
        except AIError as exc:
            raise AIError(f"Could not reach the AI model: {exc}") from exc

        raw = result.content.strip()
        source = "book"
        if ANSWER_SPLIT in raw:
            raw = ANSWER_SPLIT.join(raw.split(ANSWER_SPLIT)[:1]).strip()
            source = "additional"

        citations = self._map_citations(raw, passages)
        if passages and not citations and source == "book":
            # The model answered from context but skipped [n] markers.
            # Retry once with an explicit reminder, then fall back to the
            # retrieved passages as sources rather than showing none.
            try:
                retry = await self.provider.chat(
                    messages
                    + [
                        {"role": "assistant", "content": raw},
                        {
                            "role": "user",
                            "content": (
                                "Rewrite that answer keeping it the same, but end "
                                "every factual sentence with its passage citation "
                                "like [1] or [2]. Citations only — no other changes."
                            ),
                        },
                    ],
                    temperature=0.2,
                    max_tokens=2000,
                )
                retry_raw = retry.content.strip()
                if ANSWER_SPLIT in retry_raw:
                    retry_raw = ANSWER_SPLIT.join(
                        retry_raw.split(ANSWER_SPLIT)[:1]
                    ).strip()
                retry_citations = self._map_citations(retry_raw, passages)
                if retry_citations:
                    raw = retry_raw
                    citations = retry_citations
                    result = retry
            except AIError:
                pass
            if not citations:
                citations = [
                    {
                        "chapter_id": p.chapter_id,
                        "chapter_title": p.chapter_title,
                        "page": p.page,
                        "snippet": p.content[:240].strip(),
                    }
                    for p in passages[:3]
                ]
        elif not citations:
            source = "additional" if source == "book" else source

        # Strip citation markers from the displayed prose
        clean = re.sub(r"\[\d+(?:\]\[\d+)*\]", "", raw).strip()

        return RagAnswer(
            answer=clean,
            citations=citations,
            source=source,
            model=result.model,
            is_mock=result.is_mock,
            retrieved=len(passages),
        )

    @staticmethod
    def _build_context(passages: list[Passage]) -> str:
        blocks, used = [], 0
        for p in passages:
            loc = []
            if p.chapter_title:
                loc.append(f"chapter: {p.chapter_title}")
            if p.page:
                loc.append(f"page: {p.page}")
            header = f"[{p.index}] ({', '.join(loc) or 'no location'})"
            block = f"{header}\n{p.content.strip()}"
            if used + len(block) > MAX_CONTEXT_CHARS:
                break
            blocks.append(block)
            used += len(block)
        return "\n\n---\n\n".join(blocks)

    @staticmethod
    def _map_citations(answer: str, passages: list[Passage]) -> list[dict[str, Any]]:
        cited: dict[int, dict[str, Any]] = {}
        for num in re.findall(r"\[(\d+)\]", answer):
            idx = int(num)
            p = next((x for x in passages if x.index == idx), None)
            if p is None or idx in cited:
                continue
            cited[idx] = {
                "chapter_id": p.chapter_id,
                "chapter_title": p.chapter_title,
                "page": p.page,
                "snippet": p.content[:240].strip(),
            }
        return list(cited.values())


async def embed_chunks(
    session: AsyncSession, *, book_id: int, chunks: list[dict[str, Any]]
) -> int:
    """Embed document chunks and store them in pgvector. Returns count stored.

    Embedding API calls run 4-at-a-time (batches of 50) so long books fit
    serverless time limits; DB writes stay sequential on one session.
    """
    if not chunks:
        return 0
    provider = get_provider()
    batch_size = 50
    batches = [chunks[i : i + batch_size] for i in range(0, len(chunks), batch_size)]
    semaphore = asyncio.Semaphore(4)

    async def _embed(batch: list[dict[str, Any]]):
        async with semaphore:
            try:
                return await provider.embed(
                    [c["content"] for c in batch], prefix="doc", title=str(book_id)
                )
            except AIError as exc:
                logger.warning("Chunk embedding batch failed: %s", exc)
                return None

    results = await asyncio.gather(*[_embed(b) for b in batches])

    stored = 0
    for batch, result in zip(batches, results):
        if result is None:
            continue
        for chunk, vector in zip(batch, result.vectors):
            vec_literal = "[" + ",".join(f"{v:.6f}" for v in vector) + "]"
            try:
                await session.execute(
                    text(
                        """
                        UPDATE document_chunks
                        SET embedding = CAST(:vec AS vector)
                        WHERE id = :id
                        """
                    ),
                    {"vec": vec_literal, "id": chunk["id"]},
                )
                stored += 1
            except Exception as exc:
                logger.info("Could not store embedding (pgvector missing?): %s", exc)
                await session.rollback()
                return stored

    await session.commit()
    return stored
