"""Shared dataclasses passed between ingestion stages."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class PageSource(str, Enum):
    """How a page's text was obtained."""

    text = "text"  # native extractable text
    ocr = "ocr"  # produced by OCR and passed the quality gate
    quarantined = "quarantined"  # OCR failed/low quality; text discarded


@dataclass
class LoadedPage:
    """One page of a PDF after extraction (and OCR if needed)."""

    page_number: int  # 1-indexed
    text: str
    source: PageSource
    ocr_confidence: float | None = None
    note: str | None = None  # reason for quarantine, etc.


@dataclass
class LoadedDocument:
    """Full result of loading a single PDF file."""

    source_filename: str
    pages: list[LoadedPage] = field(default_factory=list)
    is_scanned: bool = False  # any page required OCR
    has_quarantined_pages: bool = False
    total_pages: int = 0
    ocr_pages: int = 0
    quarantined_pages: int = 0
    load_error: str | None = None

    @property
    def usable_text(self) -> str:
        """Concatenated text of pages that are safe to ingest."""
        return "\n\n".join(
            p.text for p in self.pages if p.source != PageSource.quarantined and p.text.strip()
        )

    @property
    def has_usable_text(self) -> bool:
        return bool(self.usable_text.strip())


@dataclass
class Chunk:
    """A chunk produced by structural + semantic splitting (pre-embedding)."""

    content: str
    chunk_index: int
    section_reference: str | None = None
    contextual_prefix: str | None = None
    content_hash: str | None = None
    embedding: list[float] | None = None
