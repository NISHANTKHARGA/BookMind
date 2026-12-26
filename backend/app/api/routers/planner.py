"""AI-assisted reading plans: schedule generation and daily tracking."""

from __future__ import annotations

import logging
from datetime import date, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.core.security import get_current_user
from app.database import get_db
from app.models.book import Book, BookChapter
from app.models.reading import ReadingPlan, ReadingPlanItem, ReadingProgress
from app.models.user import User
from app.schemas.reading import (
    ReadingPlanGenerate,
    ReadingPlanItemOut,
    ReadingPlanOut,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/planner", tags=["planner"])

CHARS_PER_PAGE = 1800


async def _owned_book(book_id: int, user: User, db: AsyncSession) -> Book:
    result = await db.execute(
        select(Book).where(Book.id == book_id, Book.user_id == user.id)
    )
    book = result.scalar_one_or_none()
    if book is None:
        raise NotFoundError("Book not found")
    return book


async def _owned_plan(plan_id: int, user: User, db: AsyncSession) -> ReadingPlan:
    result = await db.execute(
        select(ReadingPlan).where(
            ReadingPlan.id == plan_id, ReadingPlan.user_id == user.id
        )
    )
    plan = result.scalar_one_or_none()
    if plan is None:
        raise NotFoundError("Reading plan not found")
    return plan


async def _to_out(plan: ReadingPlan, book_title: Optional[str], db: AsyncSession) -> ReadingPlanOut:
    items = (
        (
            await db.execute(
                select(ReadingPlanItem)
                .where(ReadingPlanItem.plan_id == plan.id)
                .order_by(ReadingPlanItem.scheduled_date)
            )
        )
        .scalars()
        .all()
    )
    return ReadingPlanOut(
        id=plan.id,
        book_id=plan.book_id,
        book_title=book_title,
        daily_minutes=plan.daily_minutes,
        days_per_week=plan.days_per_week,
        pages_per_minute=plan.pages_per_minute,
        target_date=plan.target_date,
        start_date=plan.start_date,
        estimated_completion=plan.estimated_completion,
        status=plan.status,
        total_days=plan.total_days,
        days_completed=plan.days_completed,
        items=[ReadingPlanItemOut.model_validate(i) for i in items],
    )


async def _book_title(book_id: int, db: AsyncSession) -> Optional[str]:
    book = await db.get(Book, book_id)
    return book.title if book else None


@router.post("/generate", response_model=ReadingPlanOut, status_code=status.HTTP_201_CREATED)
async def generate_plan(
    payload: ReadingPlanGenerate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    book = await _owned_book(payload.book_id, user, db)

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

    # Estimate total pages: stored page_count, else chars -> pages.
    total_pages = float(book.page_count or 0)
    if total_pages <= 0:
        total_chars = (
            await db.execute(
                select(func.coalesce(func.sum(BookChapter.char_count), 0)).where(
                    BookChapter.book_id == book.id
                )
            )
        ).scalar_one()
        total_pages = max(1.0, float(total_chars) / CHARS_PER_PAGE) if total_chars else 1.0

    progress = (
        await db.execute(
            select(ReadingProgress).where(
                ReadingProgress.book_id == book.id,
                ReadingProgress.user_id == user.id,
            )
        )
    ).scalar_one_or_none()
    pct = progress.percent_complete if progress else 0.0
    remaining = max(0.0, total_pages * (1.0 - pct / 100.0))

    daily_pages = max(0.5, payload.daily_minutes * payload.pages_per_minute)
    start = payload.start_date or date.today()
    if payload.reading_days:
        allowed = {d % 7 for d in payload.reading_days}
    else:
        allowed = set(range(max(1, min(7, payload.days_per_week))))

    # Pause any previous active plan for this book.
    old_plans = (
        (
            await db.execute(
                select(ReadingPlan).where(
                    ReadingPlan.user_id == user.id,
                    ReadingPlan.book_id == book.id,
                    ReadingPlan.status == "active",
                )
            )
        )
        .scalars()
        .all()
    )
    for old in old_plans:
        old.status = "paused"

    plan = ReadingPlan(
        user_id=user.id,
        book_id=book.id,
        daily_minutes=payload.daily_minutes,
        days_per_week=payload.days_per_week,
        pages_per_minute=payload.pages_per_minute,
        target_date=payload.target_date,
        start_date=start,
        status="active",
    )
    db.add(plan)
    await db.flush()

    items: list[ReadingPlanItem] = []
    if remaining > 0:
        scheduled = start
        done_pages = 0.0
        guard = 0
        hard_stop = payload.target_date or (start + timedelta(days=366 * 2))
        while done_pages < remaining and scheduled <= hard_stop and guard < 1500:
            guard += 1
            if scheduled.weekday() not in allowed:
                scheduled += timedelta(days=1)
                continue
            chunk = min(daily_pages, remaining - done_pages)
            done_pages += chunk

            target_chapter_id = None
            if chapters:
                frac = done_pages / total_pages if total_pages else 0
                idx = min(len(chapters) - 1, int(frac * len(chapters)))
                target_chapter_id = chapters[idx].id

            items.append(
                ReadingPlanItem(
                    plan_id=plan.id,
                    scheduled_date=scheduled,
                    target_pages=round(chunk, 1),
                    target_minutes=payload.daily_minutes,
                    target_chapter_id=target_chapter_id,
                    is_milestone=False,
                )
            )
            scheduled += timedelta(days=1)

        for i, item in enumerate(items, start=1):
            if i % 7 == 0 or i == len(items):
                item.is_milestone = True

    plan.total_days = len(items)
    plan.days_completed = 0
    plan.estimated_completion = items[-1].scheduled_date if items else None
    if not items:
        plan.status = "completed"

    db.add_all(items)
    await db.commit()
    await db.refresh(plan)

    logger.info(
        "Plan %s generated for book %s: %s days, ~%.0f pages remaining",
        plan.id, book.id, plan.total_days, remaining,
    )
    return await _to_out(plan, book.title, db)


@router.get("", response_model=list[ReadingPlanOut])
async def list_plans(
    book_id: Optional[int] = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = (
        select(ReadingPlan)
        .where(ReadingPlan.user_id == user.id)
        .order_by(ReadingPlan.created_at.desc())
    )
    if book_id:
        stmt = stmt.where(ReadingPlan.book_id == book_id)
    plans = (await db.execute(stmt)).scalars().all()
    return [await _to_out(p, await _book_title(p.book_id, db), db) for p in plans]


@router.get("/{plan_id}", response_model=ReadingPlanOut)
async def get_plan(
    plan_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    plan = await _owned_plan(plan_id, user, db)
    return await _to_out(plan, await _book_title(plan.book_id, db), db)


@router.patch("/{plan_id}", response_model=ReadingPlanOut)
async def update_plan(
    plan_id: int,
    payload: dict,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    plan = await _owned_plan(plan_id, user, db)
    allowed = {"status", "daily_minutes", "days_per_week", "pages_per_minute", "target_date"}
    for key, value in payload.items():
        if key in allowed and value is not None:
            setattr(plan, key, value)
    db.add(plan)
    await db.commit()
    await db.refresh(plan)
    return await _to_out(plan, await _book_title(plan.book_id, db), db)


@router.post("/{plan_id}/items/{item_id}/complete")
async def complete_item(
    plan_id: int,
    item_id: int,
    payload: dict,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    plan = await _owned_plan(plan_id, user, db)
    item = await db.get(ReadingPlanItem, item_id)
    if item is None or item.plan_id != plan.id:
        raise NotFoundError("Plan item not found")

    item.pages_completed = float(
        payload.get("pages_completed", item.target_pages) or 0
    )
    item.minutes_completed = int(
        payload.get("minutes_completed", item.target_minutes) or 0
    )
    item.status = "done"
    if payload.get("note"):
        item.note = str(payload["note"])[:2000]

    done = (
        await db.execute(
            select(func.count(ReadingPlanItem.id)).where(
                ReadingPlanItem.plan_id == plan.id,
                ReadingPlanItem.status == "done",
            )
        )
    ).scalar_one()
    # count includes the row we just marked dirty (autoflush on query)
    plan.days_completed = int(done)
    if plan.total_days and plan.days_completed >= plan.total_days:
        plan.status = "completed"

    db.add(item)
    db.add(plan)
    await db.commit()
    await db.refresh(item)
    return {
        "item_id": item.id,
        "status": item.status,
        "pages_completed": item.pages_completed,
        "minutes_completed": item.minutes_completed,
        "plan_days_completed": plan.days_completed,
        "plan_status": plan.status,
    }


@router.delete("/{plan_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_plan(
    plan_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    plan = await _owned_plan(plan_id, user, db)
    await db.delete(plan)
    await db.commit()
