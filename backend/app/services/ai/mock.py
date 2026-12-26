"""Development-only mock provider.

STRICT RULE: every response produced here is flagged `is_mock=True` and every
payload carries an explicit `[MOCK]` marker, so mock output can never be
silently presented to a user as real AI output. It exists only so the
application can be run and tested end-to-end without spending credits.

It is selected automatically ONLY when SARVAM_API_KEY is missing/placeholder,
or when explicitly requested via AI_PROVIDER=mock.
"""

from __future__ import annotations

import hashlib
import logging
import math

from app.services.ai.base import (
    AIProvider,
    AudioResult,
    ChatResult,
    EmbeddingResult,
    ParsedDocument,
    TranscriptResult,
    TranslationResult,
)

logger = logging.getLogger(__name__)

MOCK_TAG = "[MOCK - Sarvam API key not configured]"


class MockProvider(AIProvider):
    name = "mock"

    @property
    def is_mock(self) -> bool:
        return True

    async def chat(
        self,
        messages: list[dict[str, str]],
        *,
        model: str | None = None,
        temperature: float = 0.3,
        max_tokens: int | None = None,
        response_format: dict | None = None,
    ) -> ChatResult:
        last_user = next(
            (m["content"] for m in reversed(messages) if m.get("role") == "user"), ""
        )
        system = next(
            (m["content"] for m in messages if m.get("role") == "system"), ""
        )
        context = "book context" if "CONTEXT" in system.upper() else "general"

        if response_format:
            content = self._mock_json(last_user, response_format)
        else:
            content = (
                f"{MOCK_TAG}\n\n"
                f"This is a development placeholder, not a real model answer.\n\n"
                f"- You asked: {last_user[:200] or '(empty)'}\n"
                f"- Grounding: {context}\n\n"
                f"Add SARVAM_API_KEY to `.env` to get real answers from "
                f"Sarvam 105B."
            )
        return ChatResult(content=content, model="mock", is_mock=True)

    async def embed(
        self, texts: list[str], *, prefix: str = "doc", title: str = "none"
    ) -> EmbeddingResult:
        """Deterministic 768-dim pseudo-vectors so retrieval can be tested offline."""
        vectors = []
        for t in texts:
            seed = hashlib.sha256(f"{prefix}:{title}:{t}".encode()).digest()
            vals = []
            for i in range(768):
                b = seed[i % len(seed)]
                vals.append(((b * 37 + i * 11) % 200 - 100) / 100.0)
            norm = math.sqrt(sum(v * v for v in vals)) or 1.0
            vectors.append([v / norm for v in vals])
        return EmbeddingResult(vectors=vectors, model="mock-embedding", is_mock=True)

    async def text_to_speech(
        self,
        text: str,
        *,
        language_code: str = "en-IN",
        speaker: str = "simran_en_customer",
        pace: float = 1.0,
    ) -> AudioResult:
        # A tiny valid WAV (silence) so the player pipeline works without a key.
        import io
        import wave

        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(8000)
            w.writeframes(b"\x00\x00" * 8000)  # 1s of silence
        logger.warning("MOCK TTS used - no real audio generated")
        return AudioResult(
            audio_bytes=buf.getvalue(), content_type="audio/wav", extension="wav",
            is_mock=True,
        )

    async def speech_to_text(
        self, audio: bytes, *, filename: str = "audio.wav", mode: str = "transcribe"
    ) -> TranscriptResult:
        return TranscriptResult(
            transcript=f"{MOCK_TAG} (transcript placeholder for {filename})",
            language_code="en-IN",
            language_probability=1.0,
            is_mock=True,
        )

    async def translate(
        self,
        text: str,
        *,
        source_language_code: str = "auto",
        target_language_code: str = "en-IN",
        mode: str = "formal",
    ) -> TranslationResult:
        return TranslationResult(
            translated_text=f"{MOCK_TAG} {text}",
            source_language_code=source_language_code,
            target_language_code=target_language_code,
            is_mock=True,
        )

    async def parse_document(
        self, file_bytes: bytes, *, filename: str, language: str = "en-IN"
    ) -> ParsedDocument:
        text = ""
        try:
            if filename.lower().endswith(".pdf"):
                from pypdf import PdfReader
                import io as _io

                reader = PdfReader(_io.BytesIO(file_bytes))
                text = "\n\n".join((p.extract_text() or "") for p in reader.pages)
                pages = len(reader.pages)
            else:
                pages = 1
        except Exception:
            text, pages = "", 1

        if not text.strip():
            text = (
                f"# {filename}\n\n{MOCK_TAG} - no extractable text was found in "
                f"this file. Configure SARVAM_API_KEY and Sarvam Document AI to "
                f"parse scanned documents."
            )
        return ParsedDocument(markdown=text, page_count=pages, is_mock=True)

    @staticmethod
    def _mock_json(user_text: str, response_format: dict) -> str:
        """Return a schema-shaped placeholder so downstream code can be exercised."""
        schema = (response_format or {}).get("json_schema", {}).get("schema", {})
        return _walk_schema(schema) or "{}"


def _walk_schema(schema: dict) -> str:
    import json

    def build(node: dict):
        if not isinstance(node, dict):
            return None
        t = node.get("type")
        if t == "object":
            return {
                k: build(v) for k, v in (node.get("properties") or {}).items()
            }
        if t == "array":
            item = build(node.get("items") or {})
            return [item] if item is not None else []
        if t == "integer":
            return 0
        if t == "number":
            return 0.0
        if t == "boolean":
            return False
        if t == "string":
            enum = node.get("enum")
            return enum[0] if enum else f"{MOCK_TAG} value"
        return None

    try:
        return json.dumps(build(schema) or {}, ensure_ascii=False)
    except Exception:
        return "{}"
