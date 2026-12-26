"""AI provider factory.

Selects the real Sarvam provider when a key is configured, otherwise falls
back to the clearly-labelled mock so the app still runs during development.
"""

from __future__ import annotations

import logging
import os

from app.config import settings
from app.services.ai.base import AIConfigError, AIProvider

logger = logging.getLogger(__name__)

_provider: AIProvider | None = None


def _should_use_mock() -> bool:
    forced = os.getenv("AI_PROVIDER", "").strip().lower()
    if forced == "mock":
        return True
    if forced == "sarvam":
        return False
    return not settings.sarvam_configured


def get_provider() -> AIProvider:
    """Return the process-wide AI provider (created on first use)."""
    global _provider
    if _provider is not None:
        return _provider

    if _should_use_mock():
        from app.services.ai.mock import MockProvider

        logger.warning(
            "SARVAM_API_KEY not configured - using the MOCK AI provider. "
            "All responses are flagged is_mock=True and tagged [%s].",
            "MOCK",
        )
        _provider = MockProvider()
    else:
        from app.services.ai.sarvam import SarvamProvider

        _provider = SarvamProvider(settings.sarvam_api_key)
        logger.info("AI provider: Sarvam (real API)")
    return _provider


def reset_provider() -> None:
    """Drop the cached provider (used by tests / key rotation)."""
    global _provider
    _provider = None


async def close_provider() -> None:
    global _provider
    if _provider is not None and hasattr(_provider, "aclose"):
        await _provider.aclose()
    _provider = None


__all__ = ["get_provider", "reset_provider", "close_provider", "AIProvider", "AIConfigError"]
