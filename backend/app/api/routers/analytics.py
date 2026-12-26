"""Analytics computed from real user activity (sessions, quizzes, cards).

Every number here is derived from stored rows - no invented statistics.
"""

from __future__ import annotations

import logging
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import get_current_user
from app.database import get_db
from app.models.audio import AudioProgress
from app.models.book import Book
from app.models.learning import Flashcard, FlashcardReview, QuizAttempt
from app.models.reading import ReadingProgress, ReadingSession
from app.models.user import User

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/analytics", tags=["analytics"])


def _session_day(session: ReadingSession) -> Optional[date]:
    if session.day:
        return session.day
    if session.started_at:
        return session.started_at.date()
    return None


def _streak(days: set[date]) -> int:
    today = date.today()
    start = today if today in days else today - timedelta(days=1)
    streak = 0
    cursor = start
    while cursor in days:
        streak += 1
        cursor -= timedelta(days=1)
    return streak


@router.get("/overview")
async def overview(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    books_count = (
        await db.execute(
            select(func.count(Book.id)).where(
                Book.user_id == user.id, Book.is_archived.is_(False)
            )
        )
    ).scalar_one()

    sessions = (
        (
            await db.execute(
                select(ReadingSession).where(ReadingSession.user_id == user.id)
            )
        )
        .scalars()
        .all()
    )
    days = {d for s in sessions if (d := _session_day(s)) is not None}
    total_seconds = sum(s.duration_seconds or 0 for s in sessions)

    progress_rows = (
        (
            await db.execute(
                select(ReadingProgress).where(ReadingProgress.user_id == user.id)
            )
        )
        .scalars()
        .all()
    )
    finished = sum(
        1
        for p in progress_rows
        if p.completed_at is not None or (p.percent_complete or 0) >= 100
    )
    total_pages = sum(p.total_pages_read or 0 for p in progress_rows)

    attempts = (
        (
            await db.execute(
                select(QuizAttempt).where(QuizAttempt.user_id == user.id)
            )
        )
        .scalars()
        .all()
    )
    avg_accuracy = (
        round(sum(a.accuracy or 0 for a in attempts) / len(attempts), 1)
        if attempts
        else 0.0
    )

    now = datetime.now(timezone.utc)
    due_cards = (
        await db.execute(
            select(func.count(Flashcard.id)).where(
                Flashcard.user_id == user.id,
                Flashcard.next_review_at <= now,
            )
        )
    ).scalar_one()

    reviews_total = (
        await db.execute(
            select(func.count(FlashcardReview.id)).where(
                FlashcardReview.user_id == user.id
            )
        )
    ).scalar_one()

    audio_done = (
        await db.execute(
            select(func.count(AudioProgress.id)).where(
                AudioProgress.user_id == user.id,
                AudioProgress.completed.is_(True),
            )
        )
    ).scalar_one()

    return {
        "books_count": int(books_count),
        "books_finished": finished,
        "current_streak_days": _streak(days),
        "active_today": date.today() in days,
        "total_reading_seconds": int(total_seconds),
        "total_reading_minutes": round(total_seconds / 60, 1),
        "total_pages_read": round(float(total_pages), 1),
        "reading_sessions": len(sessions),
        "quizzes_taken": len(attempts),
        "average_quiz_accuracy": avg_accuracy,
        "flashcards_due": int(due_cards),
        "flashcard_reviews_total": int(reviews_total),
        "audio_items_completed": int(audio_done),
    }


@router.get("/reading-time")
async def reading_time(
    days: int = 30,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    days = max(1, min(days, 365))
    start = date.today() - timedelta(days=days - 1)
    sessions = (
        (
            await db.execute(
                select(ReadingSession).where(
                    ReadingSession.user_id == user.id,
                    ReadingSession.day >= start,
                )
            )
        )
        .scalars()
        .all()
    )
    per_day: dict[date, int] = defaultdict(int)
    for s in sessions:
        d = _session_day(s)
        if d and d >= start:
            per_day[d] += s.duration_seconds or 0

    series = []
    for offset in range(days):
        d = start + timedelta(days=offset)
        series.append(
            {
                "date": d.isoformat(),
                "minutes": round(per_day.get(d, 0) / 60, 1),
                "seconds": per_day.get(d, 0),
            }
        )
    return {"days": days, "series": series}


@router.get("/streak")
async def streak(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    sessions = (
        (
            await db.execute(
                select(ReadingSession.day).where(
                    ReadingSession.user_id == user.id,
                    ReadingSession.day.is_not(None),
                )
            )
        )
        .scalars()
        .all()
    )
    days = set(sessions)
    # longest run
    longest = 0
    for d in days:
        if d - timedelta(days=1) not in days:
            run = 1
            cursor = d
            while cursor + timedelta(days=1) in days:
                run += 1
                cursor += timedelta(days=1)
            longest = max(longest, run)
    return {
        "current_streak_days": _streak(days),
        "longest_streak_days": longest,
        "active_days_total": len(days),
        "active_today": date.today() in days,
    }


@router.get("/weak-concepts")
async def weak_concepts(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    attempts = (
        (
            await db.execute(
                select(QuizAttempt).where(QuizAttempt.user_id == user.id)
            )
        )
        .scalars()
        .all()
    )
    quiz_counter: Counter[str] = Counter()
    for a in attempts:
        for concept in a.weak_concepts or []:
            if concept:
                quiz_counter[str(concept)] += 1

    cards = (
        (
            await db.execute(
                select(Flashcard).where(
                    Flashcard.user_id == user.id,
                    Flashcard.lapses > 0,
                    Flashcard.concept.is_not(None),
                )
            )
        )
        .scalars()
        .all()
    )
    card_counter: Counter[str] = Counter()
    for c in cards:
        card_counter[c.concept] += int(c.lapses or 0)

    concepts = set(quiz_counter) | set(card_counter)
    rows = [
        {
            "concept": name,
            "quiz_misses": quiz_counter.get(name, 0),
            "flashcard_lapses": card_counter.get(name, 0),
            "score": quiz_counter.get(name, 0) * 2 + card_counter.get(name, 0),
        }
        for name in concepts
    ]
    rows.sort(key=lambda r: r["score"], reverse=True)
    return {"weak_concepts": rows[:20]}


@router.get("/books-progress")
async def books_progress(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    rows = (
        (
            await db.execute(
                select(ReadingProgress, Book.title)
                .join(Book, Book.id == ReadingProgress.book_id)
                .where(ReadingProgress.user_id == user.id)
                .order_by(ReadingProgress.last_read_at.desc())
            )
        )
        .all()
    )
    return [
        {
            "book_id": p.book_id,
            "book_title": title,
            "percent_complete": round(p.percent_complete or 0, 1),
            "total_pages_read": round(p.total_pages_read or 0, 1),
            "total_minutes": round((p.total_seconds or 0) / 60, 1),
            "completed": p.completed_at is not None,
            "last_read_at": p.last_read_at,
        }
        for p, title in rows
    ]
