"""Audiobook, podcast and voice-interaction schemas."""

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field


class AudioGenerateRequest(BaseModel):
    book_id: int
    chapter_id: int
    language_code: str = Field(default="en-IN", max_length=10)
    speaker: str = Field(default="simran_en_customer", max_length=80)
    kind: str = Field(default="chapter", pattern="^(chapter|summary)$")
    pace: float = Field(default=1.0, ge=0.5, le=2.0)


class PodcastGenerateRequest(BaseModel):
    book_id: int
    chapter_id: int
    language_code: str = Field(default="en-IN", max_length=10)
    speakers: List[str] = Field(default_factory=lambda: ["simran_en_customer"])


class AudioFileOut(BaseModel):
    id: int
    book_id: Optional[int] = None
    chapter_id: Optional[int] = None
    kind: str
    language_code: str
    speaker: str
    duration_seconds: float
    status: str
    is_mock: bool = False
    text_preview: str = ""
    url: str = ""
    created_at: datetime

    model_config = {"from_attributes": True}


class AudioProgressIn(BaseModel):
    audio_file_id: int
    position_seconds: float = Field(ge=0)
    playback_rate: float = Field(default=1.0, ge=0.25, le=4.0)
    completed: bool = False


class VoiceAskRequest(BaseModel):
    book_id: int
    language_code: str = Field(default="auto", max_length=10)


class VoiceAskResponse(BaseModel):
    transcript: str
    language_code: Optional[str] = None
    answer: Optional[str] = None
    citations: List[dict] = []
    is_mock: bool = False
