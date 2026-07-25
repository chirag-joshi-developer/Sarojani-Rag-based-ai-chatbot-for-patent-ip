"""Content hashing for idempotent ingestion.

The SHA-256 of the raw chunk content is the natural key used to UPSERT chunks,
so re-running ingestion on the same corpus never creates duplicate rows.
"""

from __future__ import annotations

import hashlib


def content_hash(content: str) -> str:
    """SHA-256 hex digest of chunk content (whitespace-normalized)."""
    normalized = " ".join(content.split())
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()
