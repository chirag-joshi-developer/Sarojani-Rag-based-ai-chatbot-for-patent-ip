"""Semantic response cache by query-embedding similarity."""

from __future__ import annotations

import hashlib
import json
import math

from caching.redis_client import get_redis
from config.settings import get_settings
from observability.logging import get_logger
from observability.metrics import metrics

logger = get_logger(__name__)
_LIST_KEY = "semantic_response_cache"
_EXACT_PREFIX = "sem_exact:"


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)


def _exact_key(normalized_question: str) -> str:
    digest = hashlib.sha256(normalized_question.strip().lower().encode("utf-8")).hexdigest()
    return f"{_EXACT_PREFIX}{digest}"


async def get_semantic_cached(
    query_embedding: list[float],
    *,
    normalized_question: str | None = None,
) -> dict | None:
    settings = get_settings()
    threshold = settings.semantic_cache_similarity_threshold
    try:
        redis = get_redis()
        if normalized_question:
            raw_exact = await redis.get(_exact_key(normalized_question))
            if raw_exact is not None:
                metrics.cache_hits_semantic += 1
                return json.loads(raw_exact)

        entries = await redis.lrange(_LIST_KEY, 0, 49)
        for raw in entries:
            item = json.loads(raw)
            sim = _cosine(query_embedding, item["embedding"])
            if sim >= threshold:
                metrics.cache_hits_semantic += 1
                return item["response"]
    except Exception as exc:
        logger.debug("semantic cache read failed: %s", exc)
    return None


async def set_semantic_cached(
    query_embedding: list[float],
    response: dict,
    *,
    normalized_question: str | None = None,
) -> None:
    settings = get_settings()
    try:
        payload = json.dumps({"embedding": query_embedding, "response": response})
        redis = get_redis()
        pipe = redis.pipeline()
        if normalized_question:
            pipe.set(
                _exact_key(normalized_question),
                json.dumps(response),
                ex=settings.cache_ttl_seconds,
            )
        pipe.lpush(_LIST_KEY, payload)
        pipe.ltrim(_LIST_KEY, 0, 49)
        pipe.expire(_LIST_KEY, settings.cache_ttl_seconds)
        await pipe.execute()
    except Exception as exc:
        logger.debug("semantic cache write failed: %s", exc)
