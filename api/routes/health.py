"""Health and readiness endpoints."""

from fastapi import APIRouter

from api.schemas import HealthResponse, ReadyResponse
from config.settings import get_settings
from db.client import engine
from db.health import check_postgres, check_redis

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    settings = get_settings()
    pg_ok, pg_msg = await check_postgres(engine)
    redis_ok, redis_msg = await check_redis(settings)
    overall = "ok" if pg_ok and redis_ok else "degraded"
    return HealthResponse(
        status=overall,
        app="sarojani",
        environment=settings.app_env,
        postgres=pg_msg if pg_ok else f"error: {pg_msg}",
        redis=redis_msg if redis_ok else f"error: {redis_msg}",
    )


@router.get("/ready", response_model=ReadyResponse)
async def ready() -> ReadyResponse:
    return ReadyResponse()
