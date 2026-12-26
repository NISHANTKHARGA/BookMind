"""Generated audiobook files and per-user playback positions."""

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class AudioFile(Base):
    """Cached TTS output - identical text/language/voice is never regenerated."""

    __tablename__ = "audio_files"
    __table_args__ = (
        UniqueConstraint("text_hash", "language_code", "speaker", name="uq_audio_cache"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    book_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("books.id", ondelete="CASCADE"), index=True
    )
    chapter_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("book_chapters.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[str] = mapped_column(String(30), default="chapter")
    # chapter | summary | podcast
    segment_index: Mapped[int] = mapped_column(Integer, default=0)
    language_code: Mapped[str] = mapped_column(String(10), default="en-IN")
    speaker: Mapped[str] = mapped_column(String(80), default="simran_en_customer")
    model: Mapped[str] = mapped_column(String(40), default="bulbul:v4-flash")
    text_hash: Mapped[str] = mapped_column(String(64), index=True)
    text_preview: Mapped[str] = mapped_column(default="")
    file_path: Mapped[str] = mapped_column(String(1000), nullable=False)
    duration_seconds: Mapped[float] = mapped_column(Float, default=0.0)
    status: Mapped[str] = mapped_column(String(20), default="processing")
    # processing | ready | failed
    is_mock: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AudioProgress(Base):
    __tablename__ = "audio_progress"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    audio_file_id: Mapped[int] = mapped_column(
        ForeignKey("audio_files.id", ondelete="CASCADE"), nullable=False, index=True
    )
    book_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("books.id", ondelete="CASCADE"), index=True
    )
    position_seconds: Mapped[float] = mapped_column(Float, default=0.0)
    playback_rate: Mapped[float] = mapped_column(Float, default=1.0)
    completed: Mapped[bool] = mapped_column(default=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )
