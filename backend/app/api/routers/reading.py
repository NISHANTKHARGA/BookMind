"""Reading sessions, progress tracking and the reader endpoint."""

from __future__ import annotations

import logging
from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.core.security import get_current_user
from app.database import get_db
from app.models.book import Book, BookChapter
from app.models.reading import ReadingProgress, ReadingSession
from app.models.user import User
from app.schemas.reading import (
    ReadingProgressOut,
    ReadingSessionEnd,
    ReadingSessionStart,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/reading", tags=["reading"])


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


async def _owned_book(book_id: int, user: User, db: AsyncSession) -> Book:
    result = await db.execute(
        select(Book).where(Book.id == book_id, Book.user_id == user.id)
    )
    book = result.scalar_one_or_none()
    if book is None:
        raise NotFoundError("Book not found")
    return book


@router.post("/sessions/start")
async def start_session(
    payload: ReadingSessionStart,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _owned_book(payload.book_id, user, db)

    # Close any session left open from a previous visit.
    open_result = await db.execute(
        select(ReadingSession).where(
            ReadingSession.user_id == user.id,
            ReadingSession.is_active.is_(True),
        )
    )
    for stale in open_result.scalars():
        stale.is_active = False
        stale.ended_at = _utcnow()
        stale.duration_seconds = int(
            (stale.ended_at - stale.started_at).total_seconds()
        )

    session = ReadingSession(
        user_id=user.id,
        book_id=payload.book_id,
        chapter_id=payload.chapter_id,
        started_at=_utcnow(),
        day=date.today(),
    )
    db.add(session)

    progress = (
        await db.execute(
            select(ReadingProgress).where(
                ReadingProgress.book_id == payload.book_id,
                ReadingProgress.user_id == user.id,
            )
        )
    ).scalar_one_or_none()
    if progress is None:
        progress = ReadingProgress(
            user_id=user.id, book_id=payload.book_id, chapter_id=payload.chapter_id
        )
        db.add(progress)
    progress.last_read_at = _utcnow()
    if payload.chapter_id:
        progress.chapter_id = payload.chapter_id

    await db.commit()
    await db.refresh(session)
    return {"session_id": session.id, "started_at": session.started_at}


@router.post("/sessions/end")
async def end_session(
    payload: ReadingSessionEnd,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    session = (
        await db.execute(
            select(ReadingSession).where(
                ReadingSession.id == payload.session_id,
                ReadingSession.user_id == user.id,
            )
        )
    ).scalar_one_or_none()
    if session is None:
        raise NotFoundError("Reading session not found")

    now = _utcnow()
    started = session.started_at
    if started.tzinfo is None:
        started = started.replace(tzinfo=timezone.utc)

    session.ended_at = now
    session.duration_seconds = max(0, int((now - started).total_seconds()))
    session.pages_read = payload.pages_read
    session.is_active = False
    if payload.chapter_id:
        session.chapter_id = payload.chapter_id

    # Roll the session into cumulative progress.
    progress = (
        await db.execute(
            select(ReadingProgress).where(
                ReadingProgress.book_id == session.book_id,
                ReadingProgress.user_id == user.id,
            )
        )
    ).scalar_one_or_none()
    if progress is None:
        progress = ReadingProgress(user_id=user.id, book_id=session.book_id)
        db.add(progress)

    progress.total_seconds += session.duration_seconds
    progress.total_pages_read += payload.pages_read
    progress.last_read_at = now
    if payload.chapter_id:
        progress.chapter_id = payload.chapter_id

    # Recompute percent complete from chapter position when we can.
    if progress.chapter_id:
        chapter = await db.get(BookChapter, progress.chapter_id)
        book = await db.get(Book, session.book_id)
        if chapter and book:
            total = (
                await db.execute(
                    select(BookChapter).where(BookChapter.book_id == book.id)
                )
            ).scalars().all()
            if total:
                idx = next(
                    (i for i, c in enumerate(total) if c.id == chapter.id), 0
                )
                progress.chapter_position = chapter.position
                progress.percent_complete = round(
                    100.0 * (idx + min(payload.pages_read, 1)) / len(total), 1
                )
                if progress.percent_complete >= 99.5 and progress.completed_at is None:
                    progress.completed_at = now

    await db.commit()
    await db.refresh(session)
    return {
        "session_id": session.id,
        "duration_seconds": session.duration_seconds,
        "pages_read": session.pages_read,
    }


@router.get("/sessions/active")
async def active_session(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(ReadingSession).where(
            ReadingSession.user_id == user.id,
            ReadingSession.is_active.is_(True),
        )
    )
    session = result.scalar_one_or_none()
    if session is None:
        return {"session": None}
    return {
        "session": {
            "id": session.id,
            "book_id": session.book_id,
            "chapter_id": session.chapter_id,
            "started_at": session.started_at,
        }
    }


@router.put("/progress/{book_id}", response_model=ReadingProgressOut)
async def save_progress(
    book_id: int,
    payload: dict,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Reader saves scroll/position; we compute percent from the chapter."""
    await _owned_book(book_id, user, db)

    progress = (
        await db.execute(
            select(ReadingProgress).where(
                ReadingProgress.book_id == book_id,
                ReadingProgress.user_id == user.id,
            )
        )
    ).scalar_one_or_none()
    if progress is None:
        progress = ReadingProgress(user_id=user.id, book_id=book_id)
        db.add(progress)

    chapter_id = payload.get("chapter_id")
    if chapter_id:
        progress.chapter_id = chapter_id
        chapter = await db.get(BookChapter, chapter_id)
        if chapter:
            progress.chapter_position = chapter.position
    if "char_offset" in payload:
        progress.char_offset = int(payload.get("char_offset") or 0)
    progress.last_read_at = _utcnow()

    # percent from chapter position (optionally refined by in-chapter offset)
    chapters = (
        await db.execute(
            select(BookChapter)
            .where(BookChapter.book_id == book_id)
            .order_by(BookChapter.position)
        )
    ).scalars().all()
    if chapters:
        idx = next(
            (i for i, c in enumerate(chapters) if c.id == progress.chapter_id), 0
        )
        within = 0.0
        if progress.chapter_id and progress.char_offset:
            chapter = next(
                (c for c in chapters if c.id == progress.chapter_id), None
            )
            if chapter and chapter.char_count:
                within = min(1.0, progress.char_offset / chapter.char_count)
        progress.percent_complete = round(
            100.0 * (idx + within) / len(chapters), 1
        )
        if progress.percent_complete >= 99.5 and progress.completed_at is None:
            progress.completed_at = _utcnow()

    await db.commit()
    await db.refresh(progress)
    return progress


@router.get("/progress/{book_id}", response_model=ReadingProgressOut)
async def get_progress(
    book_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _owned_book(book_id, user, db)
    progress = (
        await db.execute(
            select(ReadingProgress).where(
                ReadingProgress.book_id == book_id,
                ReadingProgress.user_id == user.id,
            )
        )
    ).scalar_one_or_none()
    if progress is None:
        return ReadingProgressOut(book_id=book_id)
    return progress


@router.get("/progress")
async def list_progress(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    rows = (
        await db.execute(
            select(ReadingProgress)
            .where(ReadingProgress.user_id == user.id)
            .order_by(ReadingProgress.last_read_at.desc())
        )
    ).scalars().all()
    return [
        {
            "book_id": r.book_id,
            "percent_complete": r.percent_complete,
            "total_seconds": r.total_seconds,
            "last_read_at": r.last_read_at,
        }
        for r in rows
    ]
