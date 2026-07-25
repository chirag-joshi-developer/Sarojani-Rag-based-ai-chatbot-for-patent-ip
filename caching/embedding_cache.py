"""Query embedding cache (Redis)."""

from __future__ import annotations

import hashlib
import json

from caching.redis_client import get_redis
from config.settings import get_settings
from observability.logging import get_logger

logger = get_logger(__name__)
_PREFIX = "emb:"


def _key(text: str) -> str:
    h = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return f"{_PREFIX}{h}"


async def get_cached_embedding(text: str) -> list[float] | None:
    try:
        raw = await get_redis().get(_key(text))
        if raw is None:
            return None
        return json.loads(raw)
    except Exception as exc:
        logger.debug("embedding cache read failed: %s", exc)
        return None


async def set_cached_embedding(text: str, vector: list[float]) -> None:
    settings = get_settings()
    try:
        await get_redis().set(
            _key(text),
            json.dumps(vector),
            ex=settings.cache_ttl_seconds,
        )
    except Exception as exc:
        logger.debug("embedding cache write failed: %s", exc)
