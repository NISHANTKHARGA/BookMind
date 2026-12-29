"""Audiobooks and podcasts via Sarvam TTS, voice questions via STT + RAG.

Generated audio is cached by (text hash, language, speaker): identical
requests never re-spend credits.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import re
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, UploadFile, status
from fastapi.responses import FileResponse, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.exceptions import AIUnavailableError, NotFoundError, ValidationAppError
from app.core.security import get_current_user
from app.database import get_db
from app.models.audio import AudioFile, AudioProgress
from app.models.book import Book, BookChapter
from app.models.user import User
from app.schemas.audio import (
    AudioFileOut,
    AudioGenerateRequest,
    AudioProgressIn,
    PodcastGenerateRequest,
    VoiceAskResponse,
)
from app.services import storage as storage_svc
from app.services.ai import get_provider
from app.services.ai.base import AIError
from app.services.rag import RagService

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/audio", tags=["audio"])

TTS_CHUNK_LIMIT = 2400  # bulbul REST limit is 2,500 characters

# Native Bulbul speaker per target language. Voices are language-specific:
# an English voice synthesizing Bengali text sounds English, so mismatched
# speakers are remapped to the language default (defense in depth — the UI
# also only offers speakers matching the selected language).
DEFAULT_SPEAKER_BY_LANG = {
    "en-IN": "simran_en_customer",
    "hi-IN": "kavya_hi_conversational",
    "bn-IN": "roopa_bn_conversational",
    "ta-IN": "meenakshi_ta_narration",
    "te-IN": "kavitha_te_narration",
    "mr-IN": "mrunal_mr_narration",
    "gu-IN": "pooja_gu_conversational",
    "kn-IN": "chaitra_kn_narration",
    "ml-IN": "anagha_ml_companion",
    "pa-IN": "harpreet_pa_narration",
    "od-IN": "kavya_hi_conversational",
}

_SPEAKER_LANGS = {"en", "hi", "bn", "ta", "te", "mr", "gu", "kn", "ml", "pa", "od", "as"}


def _speaker_lang(speaker: str) -> Optional[str]:
    for tok in speaker.split("_"):
        if tok in _SPEAKER_LANGS:
            return tok
    return None


def _resolve_speaker(speaker: str, language_code: str) -> str:
    want = language_code.split("-")[0].lower()
    if _speaker_lang(speaker) == want:
        return speaker
    return DEFAULT_SPEAKER_BY_LANG.get(language_code, speaker)


async def _localize_segments(segments: list[str], target_language_code: str) -> list[str]:
    """Translate segments into the target language before TTS.

    Bulbul synthesizes the text it is given — it does not translate. Without
    this step, selecting Bengali would speak the English chapter text.
    Runs 4 translations concurrently; each chunk stays under Mayura's
    1,000-character limit.
    """
    if target_language_code.startswith("en"):
        return segments
    provider = get_provider()
    semaphore = asyncio.Semaphore(4)

    async def _one(text: str) -> str:
        async with semaphore:
            pieces: list[str] = []
            cur = ""
            for sent in re.split(r"(?<=[.!?।])\s+", text):
                sent = sent.strip()
                if not sent:
                    continue
                while len(sent) > 900:
                    cut = sent.rfind(" ", 0, 900)
                    cut = cut if cut > 0 else 900
                    pieces.append(sent[:cut].strip())
                    sent = sent[cut:].strip()
                if cur and len(cur) + 1 + len(sent) > 900:
                    pieces.append(cur.strip())
                    cur = sent
                else:
                    cur = f"{cur} {sent}" if cur else sent
            if cur.strip():
                pieces.append(cur.strip())
            outs = []
            for piece in pieces:
                r = await provider.translate(
                    piece,
                    source_language_code="auto",
                    target_language_code=target_language_code,
                )
                outs.append(r.translated_text)
            return " ".join(outs)

    results = await asyncio.gather(*[_one(s) for s in segments], return_exceptions=True)
    for r in results:
        if isinstance(r, Exception):
            raise r if isinstance(r, AIError) else AIError(str(r))
    return list(results)


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _split_for_tts(text: str, limit: int = TTS_CHUNK_LIMIT) -> list[str]:
    sentences = re.split(r"(?<=[.!?।])\s+", text or "")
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


def _estimate_seconds(text: str) -> float:
    # ~850 spoken characters per minute.
    return round(len(text) / 850.0 * 60.0, 1)


def _to_out(row: AudioFile) -> AudioFileOut:
    out = AudioFileOut.model_validate(row)
    out.url = f"/api/audio/files/{row.id}"
    return out


async def _owned_book(book_id: int, user: User, db: AsyncSession) -> Book:
    result = await db.execute(
        select(Book).where(Book.id == book_id, Book.user_id == user.id)
    )
    book = result.scalar_one_or_none()
    if book is None:
        raise NotFoundError("Book not found")
    return book


async def _synthesise_segment(
    db: AsyncSession,
    *,
    user_id: int,
    book_id: int,
    chapter_id: Optional[int],
    kind: str,
    segment_index: int,
    text: str,
    language_code: str,
    speaker: str,
    pace: float = 1.0,
    prefetched=None,
) -> AudioFile:
    """Return a cached or newly generated audio row for one text segment."""
    text_hash = _sha(text)
    cached = (
        await db.execute(
            select(AudioFile).where(
                AudioFile.text_hash == text_hash,
                AudioFile.language_code == language_code,
                AudioFile.speaker == speaker,
                AudioFile.status == "ready",
            )
        )
    ).scalar_one_or_none()
    if cached is not None:
        return cached

    row = AudioFile(
        user_id=user_id,
        book_id=book_id,
        chapter_id=chapter_id,
        kind=kind,
        segment_index=segment_index,
        language_code=language_code,
        speaker=speaker,
        model=settings.sarvam_tts_model,
        text_hash=text_hash,
        text_preview=text[:200],
        file_path="",
        duration_seconds=_estimate_seconds(text),
        status="processing",
    )
    db.add(row)
    await db.flush()

    provider = get_provider()
    try:
        result = prefetched
        if result is None:
            result = await provider.text_to_speech(
                text,
                language_code=language_code,
                speaker=speaker,
                pace=pace,
            )
    except AIError as exc:
        row.status = "failed"
        await db.commit()
        raise AIUnavailableError(f"Text-to-speech failed: {exc}") from exc

    stored_path: Optional[str] = None
    if storage_svc.configured():
        try:
            _ct = "audio/mpeg" if result.extension == "mp3" else "audio/wav"
            stored_path = await storage_svc.upload_bytes(
                "audio-files", f"{user_id}/{text_hash}.{result.extension}", result.audio_bytes, _ct
            )
        except Exception as exc:
            logger.warning("Audio storage upload failed, using local disk: %s", exc)
    if stored_path:
        row.file_path = stored_path
    else:
        dest_dir = Path(settings.audio_dir) / str(user_id)
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / f"{text_hash[:16]}.{result.extension}"
        dest.write_bytes(result.audio_bytes)
        row.file_path = str(dest)
    row.status = "ready"
    row.is_mock = result.is_mock
    if result.is_mock:
        row.model = "mock"
    db.add(row)
    await db.flush()
    return row


async def _chapter_text(
    db: AsyncSession, book_id: int, chapter_id: int
) -> BookChapter:
    chapter = await db.get(BookChapter, chapter_id)
    if chapter is None or chapter.book_id != book_id:
        raise NotFoundError("Chapter not found")
    return chapter


@router.post("/generate", response_model=AudioFileOut, status_code=status.HTTP_201_CREATED)
async def generate_audio(
    payload: AudioGenerateRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    book = await _owned_book(payload.book_id, user, db)
    chapter = await _chapter_text(db, book.id, payload.chapter_id)
    payload.speaker = _resolve_speaker(payload.speaker, payload.language_code)

    provider = get_provider()
    if payload.kind == "summary":
        cache_key = _sha(f"summary|{payload.language_code}|{payload.speaker}|{chapter.content}")
        existing = (
            await db.execute(
                select(AudioFile).where(
                    AudioFile.text_hash == cache_key,
                    AudioFile.kind == "summary",
                    AudioFile.status == "ready",
                )
            )
        ).scalar_one_or_none()
        if existing is not None and (
            storage_svc.is_sb_path(existing.file_path) or Path(existing.file_path).exists()
        ):
            return _to_out(existing)
        try:
            summarised = await provider.chat(
                [
                    {
                        "role": "system",
                        "content": "Summarise the passage in about 200 spoken words.",
                    },
                    {"role": "user", "content": chapter.content[:8000]},
                ],
                temperature=0.3,
                max_tokens=700,
            )
        except AIError as exc:
            raise AIUnavailableError(f"Summarisation failed: {exc}") from exc
        speak_text = summarised.content.strip()
        # Store the summary under its cache key by hashing the key text.
        text_for_hash = cache_key
        segments = _split_for_tts(speak_text)
        try:
            segments = await _localize_segments(segments, payload.language_code)
        except AIError as exc:
            raise AIUnavailableError(f"Translation for narration failed: {exc}") from exc
        rows = []
        for idx, segment in enumerate(segments):
            row = await _synthesise_segment(
                db,
                user_id=user.id,
                book_id=book.id,
                chapter_id=chapter.id,
                kind="summary",
                segment_index=idx,
                text=f"{text_for_hash}|{segment}",
                language_code=payload.language_code,
                speaker=payload.speaker,
                pace=payload.pace,
            )
            rows.append(row)
        await db.commit()
        return _to_out(rows[0])

    segments = _split_for_tts(chapter.content)
    if not segments:
        raise ValidationAppError("This chapter has no readable text")
    try:
        segments = await _localize_segments(segments, payload.language_code)
    except AIError as exc:
        raise AIUnavailableError(f"Translation for narration failed: {exc}") from exc

    # Fetch TTS for cache misses in parallel (4 at a time) so long chapters
    # fit serverless time limits; DB writes stay sequential below.
    hashes = [_sha(s) for s in segments]
    cached_rows: dict[str, AudioFile] = {}
    existing_rows = (
        (
            await db.execute(
                select(AudioFile).where(
                    AudioFile.text_hash.in_(hashes),
                    AudioFile.language_code == payload.language_code,
                    AudioFile.speaker == payload.speaker,
                    AudioFile.status == "ready",
                )
            )
        )
        .scalars()
        .all()
    )
    cached_rows = {r.text_hash: r for r in existing_rows}
    miss_indices = [i for i, h in enumerate(hashes) if h not in cached_rows]

    semaphore = asyncio.Semaphore(4)

    async def _fetch(segment: str):
        async with semaphore:
            try:
                return await provider.text_to_speech(
                    segment,
                    language_code=payload.language_code,
                    speaker=payload.speaker,
                    pace=payload.pace,
                )
            except AIError as exc:
                return exc

    fetched = (
        await asyncio.gather(*[_fetch(segments[i]) for i in miss_indices])
        if miss_indices
        else []
    )
    prefetched_by_idx = {
        i: res for i, res in zip(miss_indices, fetched) if not isinstance(res, Exception)
    }

    rows = []
    for idx, segment in enumerate(segments):
        if hashes[idx] in cached_rows:
            rows.append(cached_rows[hashes[idx]])
            continue
        row = await _synthesise_segment(
            db,
            user_id=user.id,
            book_id=book.id,
            chapter_id=chapter.id,
            kind="chapter",
            segment_index=idx,
            text=segment,
            language_code=payload.language_code,
            speaker=payload.speaker,
            pace=payload.pace,
            prefetched=prefetched_by_idx.get(idx),
        )
        rows.append(row)
    await db.commit()
    for row in rows:
        await db.refresh(row)
    return _to_out(rows[0])


@router.post("/podcast", response_model=list[AudioFileOut], status_code=status.HTTP_201_CREATED)
async def generate_podcast(
    payload: PodcastGenerateRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    book = await _owned_book(payload.book_id, user, db)
    chapter = await _chapter_text(db, book.id, payload.chapter_id)
    speakers = [
        _resolve_speaker(s, payload.language_code) for s in payload.speakers if s
    ] or ["simran_en_customer"]

    existing = (
        (
            await db.execute(
                select(AudioFile)
                .where(
                    AudioFile.chapter_id == chapter.id,
                    AudioFile.kind == "podcast",
                    AudioFile.language_code == payload.language_code,
                    AudioFile.status == "ready",
                )
                .order_by(AudioFile.segment_index)
            )
        )
        .scalars()
        .all()
    )
    if existing:
        return [_to_out(r) for r in existing]

    provider = get_provider()
    prompt = (
        "Write a short two-host podcast script (6-10 exchanges) discussing the "
        "passage below. Return JSON only:\n"
        '{"lines": [{"speaker": 0, "text": "..."}]}\n'
        "speaker 0 = host, speaker 1 = co-host.\n\nPASSAGE\n"
        f"{chapter.content[:8000]}"
    )
    try:
        result = await provider.chat(
            [
                {"role": "system", "content": "Return valid JSON only."},
                {"role": "user", "content": prompt},
            ],
            temperature=0.5,
            max_tokens=2000,
            response_format={"type": "json_object"},
        )
        data = json.loads(result.content[result.content.find("{") : result.content.rfind("}") + 1])
        lines = data.get("lines") if isinstance(data, dict) else None
    except (AIError, json.JSONDecodeError, ValueError):
        lines = None

    if not isinstance(lines, list) or not lines:
        sentences = re.split(r"(?<=[.!?।])\s+", chapter.content or "")
        picked = [s.strip() for s in sentences if len(s.strip()) > 60][:6]
        lines = [
            {"speaker": i % 2, "text": f"[MOCK] {s[:300]}"}
            for i, s in enumerate(picked)
        ]
    if not lines:
        raise ValidationAppError("This chapter has no readable text")

    rows = []
    for idx, line in enumerate(lines[:12]):
        if not isinstance(line, dict) or not str(line.get("text") or "").strip():
            continue
        speaker_idx = int(line.get("speaker") or 0)
        speaker = speakers[speaker_idx % len(speakers)]
        try:
            localized = await _localize_segments(
                _split_for_tts(str(line["text"])), payload.language_code
            )
        except AIError as exc:
            raise AIUnavailableError(f"Translation for narration failed: {exc}") from exc
        for sub_idx, segment in enumerate(localized):
            row = await _synthesise_segment(
                db,
                user_id=user.id,
                book_id=book.id,
                chapter_id=chapter.id,
                kind="podcast",
                segment_index=idx * 10 + sub_idx,
                text=segment,
                language_code=payload.language_code,
                speaker=speaker,
            )
            rows.append(row)
    await db.commit()
    for row in rows:
        await db.refresh(row)
    return [_to_out(r) for r in rows]


@router.get("/files/{audio_id}")
async def stream_audio(
    audio_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    row = await db.get(AudioFile, audio_id)
    if row is None or row.status != "ready":
        raise NotFoundError("Audio not found")
    if storage_svc.is_sb_path(row.file_path):
        bucket, key = storage_svc.parse_sb_path(row.file_path)
        try:
            data = await storage_svc.download_bytes(bucket, key)
        except Exception as exc:
            raise NotFoundError(f"Audio file is missing: {exc}") from exc
        media = "audio/mpeg" if key.lower().endswith(".mp3") else "audio/wav"
        return Response(content=data, media_type=media)
    path = Path(row.file_path)
    if not path.exists():
        raise NotFoundError("Audio file is missing")
    return FileResponse(path)


@router.get("/book/{book_id}", response_model=list[AudioFileOut])
async def list_book_audio(
    book_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _owned_book(book_id, user, db)
    rows = (
        (
            await db.execute(
                select(AudioFile)
                .where(
                    AudioFile.book_id == book_id,
                    AudioFile.user_id == user.id,
                )
                .order_by(AudioFile.chapter_id, AudioFile.segment_index)
            )
        )
        .scalars()
        .all()
    )
    return [_to_out(r) for r in rows]


@router.get("/chapter/{chapter_id}", response_model=list[AudioFileOut])
async def list_chapter_audio(
    chapter_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    chapter = await db.get(BookChapter, chapter_id)
    if chapter is None:
        raise NotFoundError("Chapter not found")
    await _owned_book(chapter.book_id, user, db)
    rows = (
        (
            await db.execute(
                select(AudioFile)
                .where(
                    AudioFile.chapter_id == chapter.id,
                    AudioFile.user_id == user.id,
                    AudioFile.status == "ready",
                )
                .order_by(AudioFile.segment_index)
            )
        )
        .scalars()
        .all()
    )
    return [_to_out(r) for r in rows]


@router.post("/progress")
async def save_progress(
    payload: AudioProgressIn,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    audio = await db.get(AudioFile, payload.audio_file_id)
    if audio is None:
        raise NotFoundError("Audio file not found")

    existing = (
        await db.execute(
            select(AudioProgress).where(
                AudioProgress.user_id == user.id,
                AudioProgress.audio_file_id == payload.audio_file_id,
            )
        )
    ).scalar_one_or_none()

    if existing is None:
        existing = AudioProgress(
            user_id=user.id,
            audio_file_id=payload.audio_file_id,
            book_id=audio.book_id,
        )
        db.add(existing)
    existing.position_seconds = payload.position_seconds
    existing.playback_rate = payload.playback_rate
    existing.completed = payload.completed
    await db.commit()
    await db.refresh(existing)
    return {
        "audio_file_id": existing.audio_file_id,
        "position_seconds": existing.position_seconds,
        "playback_rate": existing.playback_rate,
        "completed": existing.completed,
    }


@router.get("/progress/{audio_file_id}")
async def get_progress(
    audio_file_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    existing = (
        await db.execute(
            select(AudioProgress).where(
                AudioProgress.user_id == user.id,
                AudioProgress.audio_file_id == audio_file_id,
            )
        )
    ).scalar_one_or_none()
    if existing is None:
        return {
            "audio_file_id": audio_file_id,
            "position_seconds": 0.0,
            "playback_rate": 1.0,
            "completed": False,
        }
    return {
        "audio_file_id": existing.audio_file_id,
        "position_seconds": existing.position_seconds,
        "playback_rate": existing.playback_rate,
        "completed": existing.completed,
    }


@router.post("/voice-ask", response_model=VoiceAskResponse)
async def voice_ask(
    book_id: int = Form(...),
    language_code: str = Form("auto"),
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    book = await _owned_book(book_id, user, db)
    audio_bytes = await file.read()
    if not audio_bytes:
        raise ValidationAppError("Empty audio upload")

    provider = get_provider()
    try:
        transcript_result = await provider.speech_to_text(
            audio_bytes,
            filename=file.filename or "audio.wav",
            mode="translate" if language_code in ("en-IN",) and language_code != "auto" else "transcribe",
        )
    except AIError as exc:
        raise AIUnavailableError(f"Speech-to-text failed: {exc}") from exc

    transcript = transcript_result.transcript.strip()
    if not transcript:
        return VoiceAskResponse(
            transcript="",
            language_code=transcript_result.language_code,
            answer=None,
            citations=[],
            is_mock=transcript_result.is_mock,
        )

    rag = RagService(db)
    try:
        answer = await rag.answer(
            user_id=user.id, book_id=book.id, question=transcript
        )
    except AIError as exc:
        raise AIUnavailableError(str(exc)) from exc

    return VoiceAskResponse(
        transcript=transcript,
        language_code=transcript_result.language_code or language_code,
        answer=answer.answer,
        citations=answer.citations,
        is_mock=transcript_result.is_mock or answer.is_mock,
    )
