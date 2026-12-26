"""Provider-agnostic AI interface.

Every AI capability BookMind needs is declared here. Application code depends
only on this interface, so the concrete provider (Sarvam, mock, or anything
else) can be swapped without touching routers or business logic.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Optional


class AIError(Exception):
    """Base error for AI provider failures."""

    def __init__(self, message: str, status_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code


class AIConfigError(AIError):
    """Raised when the provider is not configured (missing key, etc.)."""


@dataclass
class ChatResult:
    content: str
    model: str = ""
    is_mock: bool = False
    usage: dict[str, Any] = field(default_factory=dict)


@dataclass
class TranscriptResult:
    transcript: str
    language_code: str | None = None
    language_probability: float | None = None
    is_mock: bool = False


@dataclass
class TranslationResult:
    translated_text: str
    source_language_code: str | None = None
    target_language_code: str | None = None
    is_mock: bool = False


@dataclass
class AudioResult:
    audio_bytes: bytes
    content_type: str = "audio/wav"
    extension: str = "wav"
    is_mock: bool = False


@dataclass
class ParsedDocument:
    markdown: str
    page_count: int = 0
    is_mock: bool = False


@dataclass
class EmbeddingResult:
    vectors: list[list[float]]
    model: str = ""
    is_mock: bool = False


class AIProvider(ABC):
    """Contract every AI provider implements."""

    name: str = "base"

    @property
    @abstractmethod
    def is_mock(self) -> bool:
        """True when responses are clearly-labelled development stubs."""

    @abstractmethod
    async def chat(
        self,
        messages: list[dict[str, str]],
        *,
        model: str | None = None,
        temperature: float = 0.3,
        max_tokens: int | None = None,
        response_format: dict | None = None,
    ) -> ChatResult: ...

    @abstractmethod
    async def embed(self, texts: list[str], *, prefix: str = "doc") -> EmbeddingResult: ...

    @abstractmethod
    async def text_to_speech(
        self,
        text: str,
        *,
        language_code: str = "en-IN",
        speaker: str = "simran_en_customer",
        pace: float = 1.0,
    ) -> AudioResult: ...

    @abstractmethod
    async def speech_to_text(
        self, audio: bytes, *, filename: str = "audio.wav", mode: str = "transcribe"
    ) -> TranscriptResult: ...

    @abstractmethod
    async def translate(
        self,
        text: str,
        *,
        source_language_code: str = "auto",
        target_language_code: str = "en-IN",
        mode: str = "formal",
    ) -> TranslationResult: ...

    @abstractmethod
    async def parse_document(
        self, file_bytes: bytes, *, filename: str, language: str = "en-IN"
    ) -> ParsedDocument: ...
