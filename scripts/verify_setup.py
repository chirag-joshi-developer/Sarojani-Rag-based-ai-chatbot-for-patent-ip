"""Check .env and dependency connectivity without starting the server."""

from __future__ import annotations

import asyncio
import sys

from config.settings import get_settings
from db.client import engine
from db.health import check_postgres, check_redis


def main() -> int:
    settings = get_settings()
    print("Sarojani setup verification\n")

    if settings.openai_api_key:
        print("[OK] OPENAI_API_KEY is set")
    else:
        print("[--] OPENAI_API_KEY is empty (required before ingestion/query)")

    if settings.langchain_tracing_v2:
        if settings.langchain_api_key:
            print("[OK] LangSmith tracing enabled and LANGCHAIN_API_KEY is set")
        else:
            print("[!!] LANGCHAIN_TRACING_V2=true but LANGCHAIN_API_KEY is empty")
    else:
        print("[--] LangSmith tracing disabled (optional)")

    async def run_checks() -> tuple[tuple[bool, str], tuple[bool, str]]:
        pg_ok, pg_msg = await check_postgres(engine)
        redis_ok, redis_msg = await check_redis(settings)
        await engine.dispose()
        return (pg_ok, pg_msg), (redis_ok, redis_msg)

    (pg_ok, pg_msg), (redis_ok, redis_msg) = asyncio.run(run_checks())

    if pg_ok:
        print(f"[OK] Postgres + pgvector: {pg_msg}")
    else:
        print(f"[FAIL] Postgres: {pg_msg}")

    if redis_ok:
        print(f"[OK] Redis: {redis_msg}")
    else:
        print(f"[FAIL] Redis: {redis_msg}")

    if pg_ok and redis_ok:
        print("\nInfra looks good. See docs/SETUP_GUIDE.md for next steps.")
        return 0
    print("\nStart services: docker compose up -d postgres redis")
    return 1


if __name__ == "__main__":
    sys.exit(main())
