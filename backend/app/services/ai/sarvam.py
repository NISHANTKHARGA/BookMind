"""Sarvam AI provider - the real integration.

Endpoints and model IDs are taken from https://docs.sarvam.ai (verified Dec 2026):

  chat          POST /v2/chat/completions      model=sarvam-105b
  embeddings    POST /v2/embeddings            model=embeddinggemma-2   (768-dim, unit length)
  text-to-speech POST /text-to-speech          model=bulbul:v4-flash
  speech-to-text POST /speech-to-text          model=saaras:v4
  translate     POST /translate                model=mayura:v1
  document AI   POST /doc-ai/v1/job/parse      -> poll -> results

Auth is the `api-subscription-key` header on every endpoint.
"""

from __future__ import annotations

import asyncio
import io
import json
import logging
from typing import Any

import httpx
from sarvamai import SarvamAI

from app.config import settings
from app.services.ai.base import (
    AIError,
    AIProvider,
    AudioResult,
    ChatResult,
    EmbeddingResult,
    ParsedDocument,
    TranscriptResult,
    TranslationResult,
)

logger = logging.getLogger(__name__)

DOC_TERMINAL_STATES = {"completed", "partially_completed", "failed", "rejected"}

# EmbeddingGemma-2 is trained with task prefixes; the API does not add them.
EMBED_QUERY_PREFIX = "task: search result | query: "
EMBED_DOC_PREFIX = "title: {title} | text: "


class SarvamProvider(AIProvider):
    name = "sarvam"

    def __init__(self, api_key: str):
        if not api_key:
            raise ValueError("SARVAM_API_KEY is required for SarvamProvider")
        self._key = api_key
        self._client = SarvamAI(api_subscription_key=api_key)
        self._http = httpx.AsyncClient(
            base_url=settings.sarvam_base_url,
            headers={"api-subscription-key": api_key},
            timeout=httpx.Timeout(120.0, connect=20.0),
        )

    @property
    def is_mock(self) -> bool:
        return False

    async def aclose(self) -> None:
        await self._http.aclose()

    # ------------------------------------------------------------------ chat
    async def chat(
        self,
        messages: list[dict[str, str]],
        *,
        model: str | None = None,
        temperature: float = 0.3,
        max_tokens: int | None = None,
        response_format: dict | None = None,
    ) -> ChatResult:
        model = model or settings.sarvam_chat_model
        payload: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
        }
        if max_tokens:
            payload["max_tokens"] = max_tokens
        if response_format:
            payload["response_format"] = response_format
        # sarvam-105b thinks by default; turn it off for low-latency chat paths
        if model == settings.sarvam_chat_model:
            payload["reasoning_effort"] = None

        try:
            response = await self._http.post("/v2/chat/completions", json=payload)
        except httpx.HTTPError as exc:
            raise AIError(f"Sarvam chat request failed: {exc}") from exc

        if response.status_code >= 400:
            raise AIError(
                self._error_detail(response), status_code=response.status_code
            )

        def _content(resp: httpx.Response) -> tuple[str, dict]:
            try:
                parsed = resp.json()
            except ValueError:
                return "", {}
            choice = ((parsed.get("choices") or [{}])[0] if isinstance(parsed, dict) else {})
            return ((choice.get("message") or {}).get("content") or ""), parsed

        content, data = _content(response)
        if not content:
            # Reasoning tokens can exhaust a tight max_tokens budget and
            # yield an empty content field. Retry once, larger budget and
            # without the reasoning toggle.
            retry_payload = dict(payload)
            retry_payload.pop("reasoning_effort", None)
            retry_payload["max_tokens"] = (max_tokens or 1500) + 1500
            try:
                retry_resp = await self._http.post(
                    "/v2/chat/completions", json=retry_payload
                )
                if retry_resp.status_code < 400:
                    content, data = _content(retry_resp)
            except httpx.HTTPError:
                pass
        if not content:
            raise AIError("Sarvam returned an empty completion")
        return ChatResult(
            content=content,
            model=data.get("model", model),
            usage=data.get("usage") or {},
        )

    # ------------------------------------------------------------- embeddings
    async def embed(
        self, texts: list[str], *, prefix: str = "doc", title: str = "none"
    ) -> EmbeddingResult:
        """Embed strings with the required EmbeddingGemma-2 task prefix."""
        if not texts:
            return EmbeddingResult(vectors=[])

        if prefix == "query":
            prepared = [f"{EMBED_QUERY_PREFIX}{t}" for t in texts]
        else:
            tpl = EMBED_DOC_PREFIX.format(title=title)
            prepared = [f"{tpl}{t}" for t in texts]

        payload = {"model": "embeddinggemma-2", "input": prepared}
        try:
            response = await self._http.post("/v2/embeddings", json=payload)
        except httpx.HTTPError as exc:
            raise AIError(f"Sarvam embeddings request failed: {exc}") from exc

        if response.status_code >= 400:
            raise AIError(
                self._error_detail(response), status_code=response.status_code
            )

        data = response.json()
        items = sorted(data.get("data", []), key=lambda d: d.get("index", 0))
        return EmbeddingResult(
            vectors=[item["embedding"] for item in items],
            model=data.get("model", "embeddinggemma-2"),
        )

    # ------------------------------------------------------------------- tts
    async def text_to_speech(
        self,
        text: str,
        *,
        language_code: str = "en-IN",
        speaker: str = "simran_en_customer",
        pace: float = 1.0,
    ) -> AudioResult:
        text = (text or "").strip()
        if not text:
            raise AIError("No text to synthesise")

        def _call():
            return self._client.text_to_speech.convert(
                text=text[:2500],  # REST limit is 2,500 characters
                language_code=language_code,
                model=settings.sarvam_tts_model,
                speaker=speaker,
                pace=pace,
                output_audio_codec="mp3",
            )

        try:
            result = await asyncio.to_thread(_call)
        except Exception as exc:  # SDK raises ApiError
            raise AIError(f"Text-to-speech failed: {exc}") from exc

        audios = getattr(result, "audios", None) or []
        if not audios:
            raise AIError("Text-to-speech returned no audio")
        import base64

        return AudioResult(
            audio_bytes=base64.b64decode(audios[0]),
            content_type="audio/mpeg",
            extension="mp3",
        )

    # ------------------------------------------------------------------- stt
    async def speech_to_text(
        self, audio: bytes, *, filename: str = "audio.wav", mode: str = "transcribe"
    ) -> TranscriptResult:
        if not audio:
            raise AIError("Empty audio upload")

        def _call():
            return self._client.speech_to_text.transcribe(
                file=(filename, io.BytesIO(audio)),
                model=settings.sarvam_stt_model,
                mode=mode,
            )

        try:
            result = await asyncio.to_thread(_call)
        except Exception as exc:
            raise AIError(f"Speech-to-text failed: {exc}") from exc

        return TranscriptResult(
            transcript=(getattr(result, "transcript", "") or "").strip(),
            language_code=getattr(result, "language_code", None),
            language_probability=getattr(result, "language_probability", None),
        )

    # ------------------------------------------------------------- translate
    async def translate(
        self,
        text: str,
        *,
        source_language_code: str = "auto",
        target_language_code: str = "en-IN",
        mode: str = "formal",
    ) -> TranslationResult:
        text = (text or "").strip()
        if not text:
            raise AIError("No text to translate")

        def _call():
            return self._client.text.translate(
                input=text[:1000],  # mayura:v1 limit is 1,000 characters
                source_language_code=source_language_code,
                target_language_code=target_language_code,
                model=settings.sarvam_translate_model,
                mode=mode,
            )

        try:
            result = await asyncio.to_thread(_call)
        except Exception as exc:
            raise AIError(f"Translation failed: {exc}") from exc

        return TranslationResult(
            translated_text=getattr(result, "translated_text", "") or "",
            source_language_code=getattr(result, "source_language_code", None)
            or source_language_code,
            target_language_code=target_language_code,
        )

    # --------------------------------------------------------------- doc AI
    async def parse_document(
        self, file_bytes: bytes, *, filename: str, language: str = "en-IN"
    ) -> ParsedDocument:
        """Submit a Parse job, poll to completion, return Markdown."""

        def _submit():
            return self._client.doc_ai.parse(
                file=[(filename, io.BytesIO(file_bytes), "application/pdf")],
                language=language,
                output_format="md",
            )

        try:
            job = await asyncio.to_thread(_submit)
        except Exception as exc:
            raise AIError(f"Document AI submit failed: {exc}") from exc

        job_id = job.job_id
        status = getattr(job, "status", "pending")
        pages = 0

        for _ in range(60):  # ~5 min ceiling
            if status in DOC_TERMINAL_STATES:
                break
            await asyncio.sleep(5)
            try:
                st = await asyncio.to_thread(
                    self._client.doc_ai.get_status, job_id=job_id
                )
            except Exception as exc:
                raise AIError(f"Document AI status failed: {exc}") from exc
            status = st.status
            usage = getattr(st, "usage", None)
            pages = getattr(usage, "pages_total", pages) or pages

        if status not in ("completed", "partially_completed"):
            raise AIError(f"Document parsing ended with status '{status}'")

        try:
            results = await asyncio.to_thread(
                self._client.doc_ai.get_results, job_id=job_id, format="md"
            )
        except Exception as exc:
            raise AIError(f"Document AI results failed: {exc}") from exc

        markdown = self._extract_markdown(results)
        if not markdown.strip():
            raise AIError("Document produced no extractable text")
        return ParsedDocument(markdown=markdown, page_count=pages)

    @staticmethod
    def _extract_markdown(results: Any) -> str:
        """The SDK result shape varies by version - dig defensively."""
        if isinstance(results, str):
            return results
        if isinstance(results, dict):
            for key in ("markdown", "md", "content", "result", "text"):
                val = results.get(key)
                if isinstance(val, str):
                    return val
                if isinstance(val, dict):
                    inner = SarvamProvider._extract_markdown(val)
                    if inner:
                        return inner
            return json.dumps(results, ensure_ascii=False)
        # object with attributes
        for key in ("markdown", "md", "content", "result", "text"):
            val = getattr(results, key, None)
            if isinstance(val, str):
                return val
            if val is not None and val is not results:
                inner = SarvamProvider._extract_markdown(val)
                if inner:
                    return inner
        return str(results)

    # --------------------------------------------------------------- helpers
    @staticmethod
    def _error_detail(response: httpx.Response) -> str:
        try:
            body = response.json()
            if isinstance(body, dict):
                err = body.get("error") or body
                if isinstance(err, dict):
                    return str(err.get("message") or err.get("detail") or body)
                return str(err)
            return str(body)
        except Exception:
            return f"HTTP {response.status_code}: {response.text[:300]}"
