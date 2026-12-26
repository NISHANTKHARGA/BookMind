"""Knowledge map: concepts and relationships extracted from a book."""

from __future__ import annotations

import json
import logging
import math
import re
from collections import Counter
from typing import Optional

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AIUnavailableError, NotFoundError, ValidationAppError
from app.core.security import get_current_user
from app.database import get_db
from app.models.book import Book, BookChapter
from app.models.knowledge import KnowledgeConcept, KnowledgeRelationship
from app.models.user import User
from app.services.ai import get_provider
from app.services.ai.base import AIError

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/knowledge", tags=["knowledge"])


async def _owned_book(book_id: int, user: User, db: AsyncSession) -> Book:
    result = await db.execute(
        select(Book).where(Book.id == book_id, Book.user_id == user.id)
    )
    book = result.scalar_one_or_none()
    if book is None:
        raise NotFoundError("Book not found")
    return book


def _concept_dict(c: KnowledgeConcept) -> dict:
    return {
        "id": c.id,
        "book_id": c.book_id,
        "chapter_id": c.chapter_id,
        "name": c.name,
        "definition": c.definition,
        "topic": c.topic,
        "importance": c.importance,
        "pos_x": c.pos_x,
        "pos_y": c.pos_y,
    }


def _relationship_dict(r: KnowledgeRelationship) -> dict:
    return {
        "id": r.id,
        "source_id": r.source_id,
        "target_id": r.target_id,
        "label": r.label,
        "weight": r.weight,
    }


def _fallback_concepts(text: str, limit: int = 15) -> list[dict]:
    """Text-derived fallback (frequent capitalised phrases) for mock mode."""
    phrases = re.findall(r"\b[A-Z][a-zA-Z]{2,}(?:\s+[A-Z][a-zA-Z]{2,}){0,2}\b", text or "")
    stop = {"Chapter", "Part", "Section", "The", "This", "Passage"}
    counter = Counter(p for p in phrases if p not in stop)
    top = counter.most_common(limit)
    max_freq = top[0][1] if top else 1
    return [
        {
            "name": name,
            "definition": None,
            "topic": None,
            "importance": round(freq / max_freq, 3) if max_freq else 0.5,
        }
        for name, freq in top
    ]


def _parse_json_obj(content: str) -> dict:
    text = (content or "").strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        return {}
    try:
        data = json.loads(text[start : end + 1])
        return data if isinstance(data, dict) else {}
    except json.JSONDecodeError:
        return {}


@router.post("/books/{book_id}/generate", status_code=status.HTTP_201_CREATED)
async def generate_map(
    book_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    book = await _owned_book(book_id, user, db)

    chapters = (
        (
            await db.execute(
                select(BookChapter)
                .where(BookChapter.book_id == book.id)
                .order_by(BookChapter.position)
            )
        )
        .scalars()
        .all()
    )
    if not chapters:
        raise ValidationAppError("This book has no readable text yet")
    picks = chapters if len(chapters) <= 3 else [chapters[0], chapters[len(chapters) // 2], chapters[-1]]
    per = 12000 // len(picks)
    text = "\n\n".join(c.content[:per] for c in picks)
    chapter_id = chapters[0].id

    provider = get_provider()
    prompt = (
        "Extract the key concepts from the passage below and how they relate. "
        "Return JSON only:\n"
        '{"concepts": [{"name": "...", "definition": "one sentence", '
        '"topic": "...", "importance": 0.0-1.0}], '
        '"relationships": [{"source": "concept name", "target": "concept name", '
        '"label": "supports|contradicts|part of|leads to|example of"}]}\n\n'
        f"PASSAGE\n{text}"
    )
    try:
        result = await provider.chat(
            [
                {"role": "system", "content": "Return valid JSON only."},
                {"role": "user", "content": prompt},
            ],
            temperature=0.4,
            max_tokens=3000,
            response_format={"type": "json_object"},
        )
        data = _parse_json_obj(result.content)
        is_mock = result.is_mock
    except AIError as exc:
        raise AIUnavailableError(f"Knowledge extraction failed: {exc}") from exc

    raw_concepts = data.get("concepts") if isinstance(data.get("concepts"), list) else []
    concepts = [
        c for c in raw_concepts if isinstance(c, dict) and str(c.get("name") or "").strip()
    ]
    if not concepts:
        concepts = _fallback_concepts(text)
        is_mock = True

    existing_names = {
        (await db.execute(
            select(KnowledgeConcept.name).where(
                KnowledgeConcept.user_id == user.id,
                KnowledgeConcept.book_id == book.id,
            )
        )).scalars().all()
    }
    existing_lower = {n.lower() for n in existing_names}

    created: list[KnowledgeConcept] = []
    by_name: dict[str, KnowledgeConcept] = {}
    total = len(concepts)
    for idx, raw in enumerate(concepts[:40]):
        name = str(raw["name"]).strip()[:300]
        if not name or name.lower() in existing_lower:
            continue
        try:
            importance = float(raw.get("importance") or 0.5)
        except (TypeError, ValueError):
            importance = 0.5
        importance = max(0.0, min(1.0, importance))
        angle = 2 * math.pi * idx / max(total, 1)
        radius = 120.0
        row = KnowledgeConcept(
            user_id=user.id,
            book_id=book.id,
            chapter_id=chapter_id,
            name=name,
            definition=(str(raw["definition"])[:2000] if raw.get("definition") else None),
            topic=(str(raw["topic"])[:300] if raw.get("topic") else None),
            importance=importance,
            pos_x=round(radius * math.cos(angle), 1),
            pos_y=round(radius * math.sin(angle), 1),
        )
        db.add(row)
        created.append(row)
        by_name[name.lower()] = row
    await db.flush()

    # Map relationships (include pre-existing concepts by name too).
    all_rows = (
        (
            await db.execute(
                select(KnowledgeConcept).where(
                    KnowledgeConcept.user_id == user.id,
                    KnowledgeConcept.book_id == book.id,
                )
            )
        )
        .scalars()
        .all()
    )
    name_to_id = {c.name.lower(): c.id for c in all_rows}
    existing_pairs = {
        (r.source_id, r.target_id, (r.label or "").lower())
        for r in (
            await db.execute(
                select(KnowledgeRelationship).where(
                    KnowledgeRelationship.user_id == user.id,
                    KnowledgeRelationship.book_id == book.id,
                )
            )
        ).scalars().all()
    }

    created_rels: list[KnowledgeRelationship] = []
    raw_rels = data.get("relationships") if isinstance(data.get("relationships"), list) else []
    for rel in raw_rels:
        if not isinstance(rel, dict):
            continue
        source_id = name_to_id.get(str(rel.get("source") or "").strip().lower())
        target_id = name_to_id.get(str(rel.get("target") or "").strip().lower())
        if not source_id or not target_id or source_id == target_id:
            continue
        label = str(rel.get("label") or "")[:300] or None
        key = (source_id, target_id, (label or "").lower())
        if key in existing_pairs:
            continue
        row = KnowledgeRelationship(
            user_id=user.id,
            book_id=book.id,
            source_id=source_id,
            target_id=target_id,
            label=label,
            weight=1.0,
        )
        db.add(row)
        created_rels.append(row)
        existing_pairs.add(key)

    await db.commit()
    for row in created:
        await db.refresh(row)
    for row in created_rels:
        await db.refresh(row)

    logger.info(
        "Knowledge map book=%s +%s concepts +%s relationships mock=%s",
        book.id, len(created), len(created_rels), is_mock,
    )
    return {
        "concepts": [_concept_dict(c) for c in created],
        "relationships": [_relationship_dict(r) for r in created_rels],
        "is_mock": is_mock,
    }


@router.get("/books/{book_id}")
async def get_map(
    book_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    book = await _owned_book(book_id, user, db)
    concepts = (
        (
            await db.execute(
                select(KnowledgeConcept)
                .where(
                    KnowledgeConcept.user_id == user.id,
                    KnowledgeConcept.book_id == book.id,
                )
                .order_by(KnowledgeConcept.importance.desc())
            )
        )
        .scalars()
        .all()
    )
    relationships = (
        (
            await db.execute(
                select(KnowledgeRelationship).where(
                    KnowledgeRelationship.user_id == user.id,
                    KnowledgeRelationship.book_id == book.id,
                )
            )
        )
        .scalars()
        .all()
    )
    return {
        "concepts": [_concept_dict(c) for c in concepts],
        "relationships": [_relationship_dict(r) for r in relationships],
        "is_mock": False,
    }


@router.post("/concepts", status_code=status.HTTP_201_CREATED)
async def create_concept(
    payload: dict,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    book_id = int(payload.get("book_id") or 0)
    name = str(payload.get("name") or "").strip()
    if not book_id or not name:
        raise ValidationAppError("book_id and name are required")
    book = await _owned_book(book_id, user, db)
    row = KnowledgeConcept(
        user_id=user.id,
        book_id=book.id,
        chapter_id=payload.get("chapter_id"),
        name=name[:300],
        definition=(str(payload["definition"])[:2000] if payload.get("definition") else None),
        topic=(str(payload["topic"])[:300] if payload.get("topic") else None),
        importance=float(payload.get("importance") or 0.5),
        pos_x=float(payload.get("pos_x") or 0.0),
        pos_y=float(payload.get("pos_y") or 0.0),
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return _concept_dict(row)


@router.delete("/concepts/{concept_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_concept(
    concept_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(KnowledgeConcept).where(
            KnowledgeConcept.id == concept_id,
            KnowledgeConcept.user_id == user.id,
        )
    )
    row = result.scalar_one_or_none()
    if row is None:
        raise NotFoundError("Concept not found")
    await db.delete(row)
    await db.commit()
