"""Supabase Storage persistence for uploads and generated audio.

Local disk does not survive serverless cold starts (Vercel), so book files
and audio are stored in Supabase Storage buckets and referenced as
``sb://<bucket>/<key>`` in the database. Falls back gracefully when
Supabase is not configured (local disk paths are used directly).
"""

from __future__ import annotations

import logging
from typing import Optional

import httpx

from app.config import settings

logger = logging.getLogger(__name__)


class StorageError(Exception):
    pass


def configured() -> bool:
    return bool(settings.supabase_url and settings.supabase_key)


def _base() -> str:
    return settings.supabase_url.rstrip("/")


def is_sb_path(path: Optional[str]) -> bool:
    return bool(path and path.startswith("sb://"))


def parse_sb_path(path: str) -> tuple[str, str]:
    rest = path[len("sb://") :]
    bucket, _, key = rest.partition("/")
    return bucket, key


def sb_path(bucket: str, key: str) -> str:
    return f"sb://{bucket}/{key}"


def _headers(content_type: Optional[str] = None) -> dict[str, str]:
    headers = {
        "apikey": settings.supabase_key,
        "Authorization": f"Bearer {settings.supabase_key}",
        "x-upsert": "true",
    }
    if content_type:
        headers["Content-Type"] = content_type
    return headers


async def upload_bytes(bucket: str, key: str, data: bytes, content_type: str) -> str:
    """Upload bytes to a bucket; returns the sb:// path."""
    if not configured():
        raise StorageError("Supabase Storage is not configured")
    url = f"{_base()}/storage/v1/object/{bucket}/{key}"
    try:
        async with httpx.AsyncClient(timeout=180) as client:
            resp = await client.post(url, content=data, headers=_headers(content_type))
    except httpx.HTTPError as exc:
        raise StorageError(f"Storage upload failed: {exc}") from exc
    if resp.status_code >= 400:
        raise StorageError(f"Storage upload failed ({resp.status_code}): {resp.text[:300]}")
    return sb_path(bucket, key)


async def download_bytes(bucket: str, key: str) -> bytes:
    if not configured():
        raise StorageError("Supabase Storage is not configured")
    url = f"{_base()}/storage/v1/object/{bucket}/{key}"
    try:
        async with httpx.AsyncClient(timeout=180) as client:
            resp = await client.get(url, headers=_headers())
    except httpx.HTTPError as exc:
        raise StorageError(f"Storage download failed: {exc}") from exc
    if resp.status_code >= 400:
        raise StorageError(f"Storage download failed ({resp.status_code}): {resp.text[:300]}")
    return resp.content


def download_bytes_sync(path: str) -> bytes:
    """Synchronous download for the document pipeline (runs in a thread)."""
    bucket, key = parse_sb_path(path)
    if not configured():
        raise StorageError("Supabase Storage is not configured")
    url = f"{_base()}/storage/v1/object/{bucket}/{key}"
    try:
        with httpx.Client(timeout=180) as client:
            resp = client.get(url, headers=_headers())
    except httpx.HTTPError as exc:
        raise StorageError(f"Storage download failed: {exc}") from exc
    if resp.status_code >= 400:
        raise StorageError(f"Storage download failed ({resp.status_code}): {resp.text[:300]}")
    return resp.content


async def delete_object(bucket: str, key: str) -> None:
    if not configured():
        return
    url = f"{_base()}/storage/v1/object/{bucket}/{key}"
    try:
        async with httpx.AsyncClient(timeout=60) as client:
            await client.delete(url, headers=_headers())
    except httpx.HTTPError as exc:
        logger.warning("Storage delete failed for %s/%s: %s", bucket, key, exc)
