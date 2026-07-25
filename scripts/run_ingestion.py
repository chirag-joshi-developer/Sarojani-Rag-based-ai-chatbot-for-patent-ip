"""Ingestion CLI: process every PDF in the raw corpus directory.

Usage:
    python scripts/run_ingestion.py [--dir data/raw_pdfs] [--limit N] [--file NAME]

Runs the full pipeline per document with progress logging and prints a summary
(documents processed, chunks created, OCR fallbacks, quarantined, failures).
Idempotent: re-running produces zero duplicate chunk rows.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
import time

# Ensure project root on path when run as a script.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from caching.redis_client import close_redis  # noqa: E402
from config.settings import get_settings  # noqa: E402
from db.client import AsyncSessionLocal, engine  # noqa: E402
from db.models import IngestionStatus  # noqa: E402
from generation.llm_client import get_llm_client  # noqa: E402
from ingestion.pipeline import DocumentIngestResult, ingest_document  # noqa: E402
from observability.logging import get_logger, setup_logging  # noqa: E402

logger = get_logger("ingestion.cli")


def _format_eta(seconds: float) -> str:
    if seconds < 0 or not seconds < float("inf"):
        return "—"
    seconds = int(seconds)
    if seconds < 60:
        return f"{seconds}s"
    minutes, secs = divmod(seconds, 60)
    if minutes < 60:
        return f"{minutes}m {secs}s"
    hours, minutes = divmod(minutes, 60)
    return f"{hours}h {minutes}m"


def _progress_bar(pct: float, width: int = 28) -> str:
    pct = max(0.0, min(100.0, pct))
    filled = int(round(width * pct / 100.0))
    return "[" + "#" * filled + "-" * (width - filled) + "]"


def _print_progress(
    *,
    done_embedded: int,
    done_total: int,
    total: int,
    elapsed_sec: float,
) -> None:
    """Progress by PDFs fully chunked & embedded; ETA from average time per PDF so far."""
    embed_pct = 100.0 * done_embedded / total if total else 100.0
    overall_pct = 100.0 * done_total / total if total else 100.0
    remaining = total - done_total
    if done_total > 0 and remaining > 0:
        eta_sec = (elapsed_sec / done_total) * remaining
    else:
        eta_sec = 0.0
    print(
        f"    {_progress_bar(embed_pct)} {embed_pct:5.1f}% embedded "
        f"({done_embedded}/{total} PDFs chunked & stored) | "
        f"run {overall_pct:5.1f}% ({done_total}/{total}) | "
        f"ETA {_format_eta(eta_sec)}"
    )



def _discover_pdfs(directory: str, only_file: str | None) -> list[str]:
    if not os.path.isdir(directory):
        return []
    paths = []
    for name in sorted(os.listdir(directory)):
        if not name.lower().endswith(".pdf"):
            continue
        if only_file and name != only_file:
            continue
        paths.append(os.path.join(directory, name))
    return paths


def _print_summary(results: list[DocumentIngestResult], usage: dict[str, int]) -> None:
    total = len(results)
    completed = [r for r in results if r.status == IngestionStatus.completed]
    quarantined = [
        r for r in results if r.status in (IngestionStatus.needs_ocr, IngestionStatus.ocr_failed)
    ]
    failed = [r for r in results if r.status == IngestionStatus.failed]
    total_chunks = sum(r.chunks_written for r in results)
    total_ocr_pages = sum(r.ocr_pages for r in results)
    total_quarantined_pages = sum(r.quarantined_pages for r in results)

    print("\n" + "=" * 64)
    print("INGESTION SUMMARY")
    print("=" * 64)
    print(f"Documents processed : {total}")
    print(f"  completed         : {len(completed)}")
    print(f"  quarantined       : {len(quarantined)}")
    print(f"  failed            : {len(failed)}")
    print(f"Chunks written      : {total_chunks}")
    print(f"OCR pages recovered : {total_ocr_pages}")
    print(f"Pages quarantined   : {total_quarantined_pages}")
    print(
        "Token usage         : "
        f"prompt={usage.get('prompt_tokens', 0)} "
        f"completion={usage.get('completion_tokens', 0)} "
        f"embedding={usage.get('embedding_tokens', 0)}"
    )

    if quarantined:
        print("\nQuarantined (review manually, not embedded):")
        for r in quarantined:
            print(f"  - {r.source_filename}: {r.error or r.status.value} "
                  f"({r.quarantined_pages}/{r.total_pages} pages)")

    if failed:
        print("\nFailed:")
        for r in failed:
            print(f"  - {r.source_filename}: {r.error}")

    docs_missing_meta = [r for r in results if r.missing_metadata]
    if docs_missing_meta:
        print("\nMetadata to backfill manually:")
        for r in docs_missing_meta:
            print(f"  - {r.source_filename}: missing {', '.join(r.missing_metadata)}")
    print("=" * 64 + "\n")


async def _run(directory: str, limit: int | None, only_file: str | None) -> int:
    setup_logging()
    paths = _discover_pdfs(directory, only_file)
    if not paths:
        print(f"No PDFs found in {directory!r}. Put corpus files there and retry.")
        return 1
    if limit:
        paths = paths[:limit]

    llm = get_llm_client()
    results: list[DocumentIngestResult] = []
    total = len(paths)
    run_start = time.perf_counter()
    try:
        for i, path in enumerate(paths, start=1):
            name = os.path.basename(path)
            print(f"[{i}/{total}] ingesting {name} ...")
            try:
                async with AsyncSessionLocal() as session:
                    result = await ingest_document(path, session, llm)
            except Exception as exc:
                result = DocumentIngestResult(
                    source_filename=name,
                    status=IngestionStatus.failed,
                    error=str(exc),
                )
                print(f"    -> failed ({exc})")
            else:
                print(f"    -> {result.status.value} ({result.chunks_written} chunks)")
            results.append(result)
            done_embedded = sum(
                1
                for r in results
                if r.status == IngestionStatus.completed and r.chunks_written > 0
            )
            elapsed = time.perf_counter() - run_start
            _print_progress(
                done_embedded=done_embedded,
                done_total=len(results),
                total=total,
                elapsed_sec=elapsed,
            )
    finally:
        _print_summary(results, llm.usage.as_dict())
        await llm.aclose()
        await close_redis()
        await engine.dispose()

    return 0 if all(r.status != IngestionStatus.failed for r in results) else 2


def main() -> int:
    settings = get_settings()
    parser = argparse.ArgumentParser(description="Sarojani ingestion pipeline")
    parser.add_argument("--dir", default=settings.raw_pdf_dir, help="Directory of PDFs")
    parser.add_argument("--limit", type=int, default=None, help="Max documents to process")
    parser.add_argument("--file", default=None, help="Only ingest this filename")
    args = parser.parse_args()
    return asyncio.run(_run(args.dir, args.limit, args.file))


if __name__ == "__main__":
    raise SystemExit(main())
