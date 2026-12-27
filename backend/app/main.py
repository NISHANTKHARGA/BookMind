"""BookMind API - FastAPI application entry point."""

from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import settings
from app.core.exceptions import AppError
from app.database import init_db

logging.basicConfig(
    level=logging.DEBUG if settings.debug else logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger("bookmind")


@asynccontextmanager
async def lifespan(app: FastAPI):
    os.makedirs(settings.upload_dir, exist_ok=True)
    os.makedirs(settings.audio_dir, exist_ok=True)
    try:
        await init_db()
        logger.info("Database tables ready")
    except Exception as exc:  # pragma: no cover
        logger.error("Database init failed: %s", exc)
        logger.error("Set DATABASE_URL in .env (Supabase connection string).")

    from app.services.ai import close_provider, get_provider

    provider = get_provider()
    if provider.is_mock:
        logger.warning(
            "AI provider is MOCK - add SARVAM_API_KEY to .env for real AI output"
        )
    else:
        logger.info("AI provider ready: Sarvam")

    yield

    await close_provider()


app = FastAPI(
    title="BookMind API",
    description=(
        "AI-powered reading companion. Turns books into personalized, "
        "multilingual, interactive learning experiences."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.backend_cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(AppError)
async def app_error_handler(request: Request, exc: AppError):
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.message, "code": exc.code},
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    # Keeps a JSON body + CORS headers on unexpected errors (e.g. transient
    # DB network drops) so the frontend shows a retryable message instead
    # of an opaque "Failed to fetch".
    logger.exception("Unhandled error on %s: %s", request.url.path, exc)
    return JSONResponse(
        status_code=503,
        content={
            "detail": "Service temporarily unavailable (database connection dropped). Please retry.",
            "code": "service_unavailable",
        },
    )


@app.get("/", tags=["health"])
async def root():
    return {
        "name": settings.app_name,
        "status": "running",
        "docs": "/docs",
        "ai_provider": "mock" if not settings.sarvam_configured else "sarvam",
    }


@app.get("/health", tags=["health"])
async def health():
    from app.services.ai import get_provider

    provider = get_provider()
    db_ok = True
    try:
        from sqlalchemy import text

        from app.database import engine

        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
    except Exception as exc:
        db_ok = False
        logger.warning("DB health check failed: %s", exc)

    return {
        "status": "ok" if db_ok else "degraded",
        "database": "connected" if db_ok else "unavailable",
        "ai_provider": provider.name,
        "ai_is_mock": provider.is_mock,
        "sarvam_configured": settings.sarvam_configured,
    }


# Routers ------------------------------------------------------------------
from app.api.routers import (  # noqa: E402
    analytics,
    audio,
    auth,
    books,
    chat,
    flashcards,
    knowledge,
    notifications,
    planner,
    reading,
    translation,
    users,
)

app.include_router(auth.router)
app.include_router(users.router)
app.include_router(books.router)
app.include_router(reading.router)
app.include_router(planner.router)
app.include_router(chat.router)
app.include_router(audio.router)
app.include_router(flashcards.router)
app.include_router(knowledge.router)
app.include_router(analytics.router)
app.include_router(notifications.router)
app.include_router(translation.router)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=True)
