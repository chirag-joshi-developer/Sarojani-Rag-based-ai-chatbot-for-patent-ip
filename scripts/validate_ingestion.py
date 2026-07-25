"""Validate Phase 3 ingestion checkpoint (read-only)."""

from __future__ import annotations

import argparse
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import func, select, text

from config.settings import get_settings
from db.client import AsyncSessionLocal, engine
from db.models import Chunk, Document, IngestionStatus


async def validate(pdf_dir: str | None) -> int:
    settings = get_settings()
    pdf_dir = pdf_dir or settings.raw_pdf_dir
    pdf_count = 0
    if os.path.isdir(pdf_dir):
        pdf_count = sum(1 for n in os.listdir(pdf_dir) if n.lower().endswith(".pdf"))

    async with AsyncSessionLocal() as session:
        doc_rows = await session.execute(
            select(Document.ingestion_status, func.count())
            .group_by(Document.ingestion_status)
        )
        by_status = dict(doc_rows.all())
        chunk_total = await session.scalar(select(func.count()).select_from(Chunk))
        null_emb = await session.scalar(
            select(func.count()).select_from(Chunk).where(Chunk.embedding.is_(None))
        )
        unique_hashes = await session.scalar(select(func.count(func.distinct(Chunk.content_hash))))
        ext = await session.execute(text("SELECT extname FROM pg_extension WHERE extname = 'vector'"))
        has_vector = ext.scalar_one_or_none() is not None

    await engine.dispose()

    completed = by_status.get(IngestionStatus.completed, 0)
    print("Sarojani Phase 3 validation\n")
    print(f"  PDFs in {pdf_dir!r}     : {pdf_count}")
    print(f"  documents (completed)  : {completed}")
    print(f"  documents (all statuses): {sum(by_status.values())}")
    for status, count in sorted(by_status.items(), key=lambda x: x[0].value):
        print(f"    - {status.value}: {count}")
    print(f"  chunks                 : {chunk_total}")
    print(f"  chunks with embedding  : {(chunk_total or 0) - (null_emb or 0)}")
    print(f"  unique content_hash    : {unique_hashes}")
    print(f"  pgvector extension     : {'yes' if has_vector else 'NO'}")

    ok = True
    if not has_vector:
        print("\n[FAIL] pgvector not enabled")
        ok = False
    if null_emb and null_emb > 0:
        print(f"\n[FAIL] {null_emb} chunks missing embeddings")
        ok = False
    if unique_hashes != chunk_total:
        print("\n[FAIL] duplicate content_hash rows detected")
        ok = False
    if completed == 0:
        print("\n[FAIL] no completed documents")
        ok = False
    if pdf_count and completed < pdf_count:
        print(f"\n[WARN] only {completed}/{pdf_count} PDFs ingested — re-run when online:")
        print("       python scripts/run_ingestion.py")
    if ok and completed > 0 and null_emb == 0:
        print("\n[OK] Phase 3 checkpoint met: embedded corpus ready for retrieval.")
    return 0 if ok else 1


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate ingestion / Phase 3")
    parser.add_argument("--dir", default=None, help="PDF directory to compare counts")
    args = parser.parse_args()
    return asyncio.run(validate(args.dir))


if __name__ == "__main__":
    raise SystemExit(main())
