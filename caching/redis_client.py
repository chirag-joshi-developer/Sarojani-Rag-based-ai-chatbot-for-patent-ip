"""Redis client and cache-layer wrappers.

Phase 3 uses the contextual-annotation cache (content_hash -> annotation) so
re-running ingestion does not re-spend LLM calls on unchanged chunks. Later
phases add embedding and semantic-response caches on the same client.
"""

from __future__ import annotations

import redis.asyncio as aioredis

from config.settings import get_settings
from observability.logging import get_logger

logger = get_logger(__name__)

_ANNOTATION_PREFIX = "annotation:"

_client: aioredis.Redis | None = None


def get_redis() -> aioredis.Redis:
    """Return a lazily-instantiated shared async Redis client."""
    global _client
    if _client is None:
        settings = get_settings()
        _client = aioredis.from_url(settings.redis_url, decode_responses=True)
    return _client


async def get_cached_annotation(content_hash: str) -> str | None:
    """Return a cached contextual annotation for a chunk hash, if present."""
    try:
        return await get_redis().get(f"{_ANNOTATION_PREFIX}{content_hash}")
    except Exception as exc:  # cache must never break ingestion
        logger.warning("annotation cache read failed: %s", exc)
        return None


async def set_cached_annotation(content_hash: str, annotation: str) -> None:
    """Store a contextual annotation keyed by chunk content hash."""
    settings = get_settings()
    try:
        await get_redis().set(
            f"{_ANNOTATION_PREFIX}{content_hash}",
            annotation,
            ex=settings.cache_ttl_seconds,
        )
    except Exception as exc:
        logger.warning("annotation cache write failed: %s", exc)


async def close_redis() -> None:
    global _client
    if _client is not None:
        await _client.aclose()
        _client = None
