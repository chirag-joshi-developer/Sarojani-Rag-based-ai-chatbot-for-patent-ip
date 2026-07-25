"""Manual retrieval smoke test (requires ingested corpus + OpenAI key)."""

from __future__ import annotations

import argparse
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from db.client import AsyncSessionLocal, engine
from generation.llm_client import get_llm_client
from retrieval.domain_gate import check_domain
from retrieval.hybrid import hybrid_retrieve


async def _run(query: str, skip_gate: bool) -> int:
    llm = get_llm_client()
    try:
        if not skip_gate:
            gate = await check_domain(query, llm)
            print(f"Domain gate: in_domain={gate.in_domain} sim={gate.similarity:.3f} "
                  f"(threshold {gate.threshold})")
            if not gate.in_domain:
                print(gate.message or "Refused.")
                return 0

        async with AsyncSessionLocal() as session:
            hits = await hybrid_retrieve(session, query, llm)
        print(f"\nTop {len(hits)} chunks:\n")
        for i, h in enumerate(hits, 1):
            ref = h.section_reference or "—"
            print(f"{i}. [{h.score:.4f}] {h.document_title[:80]} ({ref})")
            print(f"   {h.content[:200].replace(chr(10), ' ')}...\n")
    finally:
        await llm.aclose()
        await engine.dispose()
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Test hybrid retrieval")
    parser.add_argument("query", help="Question to retrieve for")
    parser.add_argument("--skip-gate", action="store_true")
    args = parser.parse_args()
    return asyncio.run(_run(args.query, args.skip_gate))


if __name__ == "__main__":
    raise SystemExit(main())
