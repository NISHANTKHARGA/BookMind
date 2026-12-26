"""Book and chapter schemas."""

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field


class BookOut(BaseModel):
    id: int
    title: str
    author: Optional[str] = None
    language: str
    category: Optional[str] = None
    cover_url: Optional[str] = None
    file_type: Optional[str] = None
    page_count: Optional[int] = None
    status: str
    processing_stage: Optional[str] = None
    error_message: Optional[str] = None
    is_favorite: bool
    is_archived: bool
    collection: Optional[str] = None
    created_at: datetime
    updated_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class BookDetail(BookOut):
    description: Optional[str] = None
    chapter_count: int = 0
    progress_percent: float = 0.0
    current_chapter_id: Optional[int] = None
    current_chapter_title: Optional[str] = None


class ChapterOut(BaseModel):
    id: int
    position: int
    title: str
    page_start: Optional[int] = None
    page_end: Optional[int] = None
    char_count: int = 0

    model_config = {"from_attributes": True}


class ChapterContent(ChapterOut):
    content: str


class BookUpdate(BaseModel):
    title: Optional[str] = None
    author: Optional[str] = None
    category: Optional[str] = None
    collection: Optional[str] = None
    is_favorite: Optional[bool] = None
    is_archived: Optional[bool] = None


class BookmarkIn(BaseModel):
    chapter_id: Optional[int] = None
    label: Optional[str] = Field(default=None, max_length=300)
    char_offset: int = 0


class HighlightIn(BaseModel):
    chapter_id: Optional[int] = None
    selected_text: str = Field(min_length=1, max_length=5000)
    color: str = "amber"
    char_start: int = 0
    char_end: int = 0


class NoteIn(BaseModel):
    chapter_id: Optional[int] = None
    title: Optional[str] = Field(default=None, max_length=300)
    body: str = ""
    source: str = "manual"
