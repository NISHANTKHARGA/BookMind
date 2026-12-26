"""Reading planner, progress and session schemas."""

from datetime import date, datetime
from typing import List, Optional

from pydantic import BaseModel, Field


class ReadingPlanGenerate(BaseModel):
    book_id: int
    daily_minutes: int = Field(default=20, ge=5, le=480)
    days_per_week: int = Field(default=5, ge=1, le=7)
    pages_per_minute: float = Field(default=2.0, ge=0.2, le=20.0)
    target_date: Optional[date] = None
    start_date: Optional[date] = None
    reading_days: Optional[List[int]] = None  # 0=Mon .. 6=Sun


class ReadingPlanItemOut(BaseModel):
    id: int
    scheduled_date: date
    target_pages: float
    target_minutes: int
    pages_completed: float
    minutes_completed: int
    status: str
    is_milestone: bool
    note: Optional[str] = None

    model_config = {"from_attributes": True}


class ReadingPlanOut(BaseModel):
    id: int
    book_id: int
    book_title: Optional[str] = None
    daily_minutes: int
    days_per_week: int
    pages_per_minute: float
    target_date: Optional[date] = None
    start_date: date
    estimated_completion: Optional[date] = None
    status: str
    total_days: int
    days_completed: int
    items: List[ReadingPlanItemOut] = []

    model_config = {"from_attributes": True}


class ReadingSessionStart(BaseModel):
    book_id: int
    chapter_id: Optional[int] = None


class ReadingSessionEnd(BaseModel):
    session_id: int
    pages_read: float = Field(default=0.0, ge=0)
    chapter_id: Optional[int] = None


class ReadingProgressOut(BaseModel):
    book_id: int
    chapter_id: Optional[int] = None
    chapter_position: int = 0
    char_offset: int = 0
    percent_complete: float = 0.0
    total_pages_read: float = 0.0
    total_seconds: int = 0
    last_read_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None

    model_config = {"from_attributes": True}
