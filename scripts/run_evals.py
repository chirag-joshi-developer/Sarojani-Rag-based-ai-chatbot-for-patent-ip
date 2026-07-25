"""Run labeled eval questions (smoke / regression)."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from db.client import AsyncSessionLocal, engine
from generation.llm_client import get_llm_client
from agent.runner import run_query


async def _run(path: str) -> int:
    items = json.loads(open(path, encoding="utf-8").read())
    llm = get_llm_client()
    passed = 0
    try:
        async with AsyncSessionLocal() as session:
            for item in items:
                q = item["question"]
                resp = await run_query(session, q, llm)
                ok = True
                if item.get("expect_refused"):
                    ok = resp.get("refused") is True
                elif item.get("must_contain_any"):
                    ans = (resp.get("answer") or "").lower()
                    ok = any(s.lower() in ans for s in item["must_contain_any"])
                print(f"[{'PASS' if ok else 'FAIL'}] {q[:60]}...")
                if ok:
                    passed += 1
    finally:
        await llm.aclose()
        await engine.dispose()
    print(f"\n{passed}/{len(items)} passed")
    return 0 if passed == len(items) else 1


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--file", default="./data/evals/questions.json")
    args = parser.parse_args()
    return asyncio.run(_run(args.file))


if __name__ == "__main__":
    raise SystemExit(main())
