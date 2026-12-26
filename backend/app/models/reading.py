"""Reading sessions, progress and AI-generated reading plans."""

from datetime import date, datetime, timezone
from typing import Optional

from sqlalchemy import (
    JSON,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class ReadingSession(Base):
    """A real reading session - drives streaks and analytics."""

    __tablename__ = "reading_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    book_id: Mapped[int] = mapped_column(
        ForeignKey("books.id", ondelete="CASCADE"), nullable=False, index=True
    )
    chapter_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("book_chapters.id", ondelete="SET NULL")
    )
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, index=True
    )
    ended_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    duration_seconds: Mapped[int] = mapped_column(Integer, default=0)
    pages_read: Mapped[float] = mapped_column(Float, default=0.0)
    day: Mapped[Optional[date]] = mapped_column(Date, index=True)
    is_active: Mapped[bool] = mapped_column(default=True)


class ReadingProgress(Base):
    __tablename__ = "reading_progress"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    book_id: Mapped[int] = mapped_column(
        ForeignKey("books.id", ondelete="CASCADE"), nullable=False, index=True
    )
    chapter_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("book_chapters.id", ondelete="SET NULL")
    )
    chapter_position: Mapped[int] = mapped_column(Integer, default=0)
    char_offset: Mapped[int] = mapped_column(Integer, default=0)
    percent_complete: Mapped[float] = mapped_column(Float, default=0.0)
    total_pages_read: Mapped[float] = mapped_column(Float, default=0.0)
    total_seconds: Mapped[int] = mapped_column(Integer, default=0)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    last_read_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )


class ReadingPlan(Base):
    __tablename__ = "reading_plans"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    book_id: Mapped[int] = mapped_column(
        ForeignKey("books.id", ondelete="CASCADE"), nullable=False, index=True
    )
    daily_minutes: Mapped[int] = mapped_column(Integer, default=20)
    days_per_week: Mapped[int] = mapped_column(Integer, default=5)
    pages_per_minute: Mapped[float] = mapped_column(Float, default=2.0)
    target_date: Mapped[Optional[date]] = mapped_column(Date)
    start_date: Mapped[date] = mapped_column(Date, default=date.today)
    estimated_completion: Mapped[Optional[date]] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20), default="active")
    # active | completed | paused
    total_days: Mapped[int] = mapped_column(Integer, default=0)
    days_completed: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    items = relationship(
        "ReadingPlanItem",
        back_populates="plan",
        cascade="all, delete-orphan",
        order_by="ReadingPlanItem.scheduled_date",
    )


class ReadingPlanItem(Base):
    __tablename__ = "reading_plan_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    plan_id: Mapped[int] = mapped_column(
        ForeignKey("reading_plans.id", ondelete="CASCADE"), nullable=False, index=True
    )
    scheduled_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    target_pages: Mapped[float] = mapped_column(Float, default=0.0)
    target_minutes: Mapped[int] = mapped_column(Integer, default=20)
    target_chapter_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("book_chapters.id", ondelete="SET NULL")
    )
    pages_completed: Mapped[float] = mapped_column(Float, default=0.0)
    minutes_completed: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(20), default="pending")
    # pending | done | missed | rescheduled
    is_milestone: Mapped[bool] = mapped_column(default=False)
    note: Mapped[Optional[str]] = mapped_column(Text)

    plan = relationship("ReadingPlan", back_populates="items")
