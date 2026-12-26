"""Translation endpoint (Sarvam Mayura via the AI provider layer)."""

from __future__ import annotations

import logging
import re

from fastapi import APIRouter, Depends

from app.core.exceptions import AIUnavailableError
from app.core.security import get_current_user
from app.models.user import User
from app.schemas.translation import TranslateRequest, TranslateResponse
from app.services.ai import get_provider
from app.services.ai.base import AIError

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/translate", tags=["translation"])

# mayura:v1 accepts 1,000 characters per call - chunk safely under that.
CHUNK_LIMIT = 900

LANGUAGES = [
    {"code": "en-IN", "name": "English"},
    {"code": "hi-IN", "name": "Hindi"},
    {"code": "bn-IN", "name": "Bengali"},
    {"code": "ta-IN", "name": "Tamil"},
    {"code": "te-IN", "name": "Telugu"},
    {"code": "mr-IN", "name": "Marathi"},
    {"code": "gu-IN", "name": "Gujarati"},
    {"code": "kn-IN", "name": "Kannada"},
    {"code": "ml-IN", "name": "Malayalam"},
    {"code": "pa-IN", "name": "Punjabi"},
    {"code": "od-IN", "name": "Odia"},
]


def _split_chunks(text: str, limit: int = CHUNK_LIMIT) -> list[str]:
    """Split on sentence boundaries so chunks stay under the API limit."""
    sentences = re.split(r"(?<=[.!?।॥])\s+", text)
    chunks: list[str] = []
    current = ""
    for sent in sentences:
        sent = sent.strip()
        if not sent:
            continue
        while len(sent) > limit:
            cut = sent.rfind(" ", 0, limit)
            cut = cut if cut > 0 else limit
            chunks.append(sent[:cut].strip())
            sent = sent[cut:].strip()
        if current and len(current) + 1 + len(sent) > limit:
            chunks.append(current.strip())
            current = sent
        else:
            current = f"{current} {sent}" if current else sent
    if current.strip():
        chunks.append(current.strip())
    return chunks


@router.get("/languages")
async def list_languages(user: User = Depends(get_current_user)):
    return {"languages": LANGUAGES}


@router.post("", response_model=TranslateResponse)
async def translate_text(
    payload: TranslateRequest,
    user: User = Depends(get_current_user),
):
    provider = get_provider()
    chunks = _split_chunks(payload.text)
    if not chunks:
        return TranslateResponse(translated_text="")

    parts: list[str] = []
    is_mock = provider.is_mock
    source_lang = payload.source_language_code

    try:
        for chunk in chunks:
            result = await provider.translate(
                chunk,
                source_language_code=payload.source_language_code,
                target_language_code=payload.target_language_code,
                mode=payload.mode,
            )
            parts.append(result.translated_text)
            if result.source_language_code and source_lang == "auto":
                source_lang = result.source_language_code
            is_mock = is_mock or result.is_mock
    except AIError as exc:
        raise AIUnavailableError(f"Translation failed: {exc}") from exc

    return TranslateResponse(
        translated_text=" ".join(p.strip() for p in parts if p.strip()),
        source_language_code=source_lang,
        target_language_code=payload.target_language_code,
        is_mock=is_mock,
    )
