"""Health checks for dependencies."""

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

import redis.asyncio as aioredis

from config.settings import Settings


async def check_postgres(engine: AsyncEngine) -> tuple[bool, str]:
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
            ext = await conn.execute(text("SELECT extname FROM pg_extension WHERE extname = 'vector'"))
            if ext.scalar_one_or_none() is None:
                return False, "pgvector extension not installed"
        return True, "ok"
    except Exception as exc:
        return False, str(exc)


async def check_redis(settings: Settings) -> tuple[bool, str]:
    client = aioredis.from_url(settings.redis_url, decode_responses=True)
    try:
        pong = await client.ping()
        if pong:
            return True, "ok"
        return False, "no pong"
    except Exception as exc:
        return False, str(exc)
    finally:
        await client.aclose()
