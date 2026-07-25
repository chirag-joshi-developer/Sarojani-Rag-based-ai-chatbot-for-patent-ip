"""Redis sliding-window rate limit per client IP."""

from __future__ import annotations

import time

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from caching.redis_client import get_redis
from config.settings import get_settings


def _client_ip(request: Request) -> str:
    settings = get_settings()
    if settings.app_env == "production":
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            return forwarded.split(",")[0].strip()
    if request.client:
        return request.client.host
    return "unknown"


class RateLimitMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        if request.url.path in (
            "/",
            "/chat",
            "/health",
            "/ready",
            "/metrics",
            "/docs",
            "/openapi.json",
            "/redoc",
        ):
            return await call_next(request)

        settings = get_settings()
        client = _client_ip(request)
        window = 60
        key = f"rl:{client}:{int(time.time()) // window}"
        try:
            redis = get_redis()
            count = await redis.incr(key)
            if count == 1:
                await redis.expire(key, window + 1)
            if count > settings.rate_limit_requests_per_minute:
                return JSONResponse(
                    status_code=429,
                    content={"detail": "rate limit exceeded"},
                )
        except Exception:
            pass  # fail open if Redis unavailable
        return await call_next(request)
