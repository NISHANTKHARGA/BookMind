"""Application configuration loaded from environment variables."""

import os
from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Central settings for the BookMind backend."""

    model_config = SettingsConfigDict(
        env_file=str(Path(__file__).resolve().parents[2] / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # App
    app_name: str = "BookMind"
    debug: bool = False
    frontend_url: str = "http://localhost:5173"

    # Database
    database_url: str = "postgresql+asyncpg://postgres:password@localhost:5432/bookmind"
    supabase_url: str = ""
    supabase_key: str = ""

    # Auth
    jwt_secret: str = "change-me-to-a-long-random-string"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60 * 24 * 7  # 7 days

    # Sarvam AI
    sarvam_api_key: str = ""
    sarvam_chat_model: str = "sarvam-105b"
    sarvam_tts_model: str = "bulbul:v4-flash"
    sarvam_stt_model: str = "saaras:v4"
    sarvam_translate_model: str = "mayura:v1"
    sarvam_base_url: str = "https://api.sarvam.ai"

    # When true (and no API key), AI routes return clearly-labelled mock output.
    allow_mock_ai: bool = True

    # Uploads (on Vercel the FS is read-only except /tmp - set UPLOAD_DIR /
    # AUDIO_DIR env vars to /tmp/... there)
    upload_dir: str = Field(default_factory=lambda: os.environ.get("UPLOAD_DIR", "uploads"))
    audio_dir: str = Field(default_factory=lambda: os.environ.get("AUDIO_DIR", "audio"))
    max_upload_mb: int = 50
    allowed_extensions: set = {"pdf", "epub"}

    # CORS
    backend_cors_origins: List[str] = Field(
        default=["http://localhost:5173", "http://localhost:8000"]
    )

    @field_validator("backend_cors_origins", mode="before")
    @classmethod
    def _split_origins(cls, value):
        if isinstance(value, str):
            value = value.strip()
            if value.startswith("["):
                import json

                return json.loads(value)
            return [v.strip() for v in value.split(",") if v.strip()]
        return value

    @property
    def sarvam_configured(self) -> bool:
        return bool(self.sarvam_api_key and self.sarvam_api_key != "your-sarvam-api-key")


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
