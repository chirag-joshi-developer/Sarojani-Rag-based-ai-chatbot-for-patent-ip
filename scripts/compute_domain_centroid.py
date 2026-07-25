"""Compute and save domain centroid from embedded chunks in Postgres."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import func, select, text

from config.settings import get_settings
from db.client import AsyncSessionLocal, engine
from db.models import Chunk


async def compute(sample_size: int, out_path: str) -> None:
    async with AsyncSessionLocal() as session:
        # Random sample of chunk embeddings (stable enough for a static corpus).
        subq = (
            select(Chunk.embedding)
            .where(Chunk.embedding.is_not(None))
            .order_by(func.random())
            .limit(sample_size)
        )
        rows = (await session.execute(subq)).scalars().all()
        if not rows:
            raise SystemExit("No chunk embeddings in database. Run ingestion first.")

        dim = len(rows[0])
        sums = [0.0] * dim
        for emb in rows:
            for i, v in enumerate(emb):
                sums[i] += float(v)
        n = len(rows)
        centroid = [s / n for s in sums]

    payload = {
        "dimensions": dim,
        "sample_size": n,
        "centroid": centroid,
    }
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(payload, f)
    print(f"Wrote domain centroid ({n} samples, dim={dim}) -> {out_path}")
    await engine.dispose()


def main() -> int:
    settings = get_settings()
    parser = argparse.ArgumentParser(description="Compute domain centroid for out-of-domain gate")
    parser.add_argument("--sample", type=int, default=400, help="Random chunk sample size")
    parser.add_argument("--out", default="./data/domain_centroid.json")
    args = parser.parse_args()
    asyncio.run(compute(args.sample, args.out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
