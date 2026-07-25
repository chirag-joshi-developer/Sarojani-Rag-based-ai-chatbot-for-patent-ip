"""End-to-end ingestion for a single document.

Wires the stages together: load (with OCR/quarantine) -> metadata -> structural
split -> chunk -> contextual annotate -> embed -> upsert. Returns a structured
per-document result for the run summary. Never raises for a single bad file;
failures are captured in the result so the batch continues.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from sqlalchemy.ext.asyncio import AsyncSession

from db.models import IngestionStatus
from generation.llm_client import LLMClient
from ingestion.chunker import chunk_units
from ingestion.contextual_annotator import annotate_chunks
from ingestion.embed_and_store import embed_chunks, upsert_chunks, upsert_document
from ingestion.loaders import load_pdf
from ingestion.metadata import extract_metadata
from ingestion.structural_split import split_structure
from observability.logging import get_logger, log_extra

logger = get_logger(__name__)


@dataclass
class DocumentIngestResult:
    source_filename: str
    status: IngestionStatus
    chunks_written: int = 0
    total_pages: int = 0
    ocr_pages: int = 0
    quarantined_pages: int = 0
    is_scanned: bool = False
    missing_metadata: list[str] = field(default_factory=list)
    error: str | None = None


async def ingest_document(
    path: str, session: AsyncSession, llm: LLMClient
) -> DocumentIngestResult:
    """Ingest one PDF. Commits its own transaction on success."""
    loaded = load_pdf(path)
    filename = loaded.source_filename

    result = DocumentIngestResult(
        source_filename=filename,
        status=IngestionStatus.processing,
        total_pages=loaded.total_pages,
        ocr_pages=loaded.ocr_pages,
        quarantined_pages=loaded.quarantined_pages,
        is_scanned=loaded.is_scanned,
    )

    # Hard load failure.
    if loaded.load_error:
        result.status = IngestionStatus.failed
        result.error = loaded.load_error
        return result

    text = loaded.usable_text
    metadata = extract_metadata(text, filename)
    result.missing_metadata = metadata.missing
    if metadata.missing:
        logger.debug(
            "optional metadata not parsed; storing only available fields",
            extra=log_extra(source_filename=filename, missing=metadata.missing),
        )

    # No usable text: quarantine the document (store a row, no chunks).
    if not loaded.has_usable_text:
        status = (
            IngestionStatus.needs_ocr
            if loaded.has_quarantined_pages
            else IngestionStatus.failed
        )
        try:
            await upsert_document(
                session, metadata, filename, is_scanned=loaded.is_scanned, ingestion_status=status
            )
            await session.commit()
        except Exception as exc:
            await session.rollback()
            result.status = IngestionStatus.failed
            result.error = f"failed to store quarantined document: {exc}"
            return result
        result.status = status
        result.error = "no usable text extracted (scanned/OCR-failed)"
        logger.warning("document quarantined", extra=log_extra(source_filename=filename, status=status.value))
        return result

    # Structural split -> chunk -> annotate -> embed.
    units = split_structure(text, doc_type=metadata.doc_type.value)
    chunks = await chunk_units(units, embed_fn=llm.embed)
    if not chunks:
        result.status = IngestionStatus.failed
        result.error = "no chunks produced from usable text"
        return result

    await annotate_chunks(
        chunks,
        title=metadata.title,
        doc_type=metadata.doc_type.value,
        document_text=text,
        llm=llm,
    )
    await embed_chunks(chunks, llm)

    # Persist. Partially-scanned docs are marked completed but flagged is_scanned.
    try:
        doc_id = await upsert_document(
            session,
            metadata,
            filename,
            is_scanned=loaded.is_scanned,
            ingestion_status=IngestionStatus.completed,
        )
        written = await upsert_chunks(session, doc_id, chunks)
        await session.commit()
    except Exception as exc:
        await session.rollback()
        result.status = IngestionStatus.failed
        result.error = f"failed to persist: {exc}"
        logger.error("persist failed", extra=log_extra(source_filename=filename, error=str(exc)))
        return result

    result.status = IngestionStatus.completed
    result.chunks_written = written
    logger.info(
        "document ingested",
        extra=log_extra(source_filename=filename, chunks=written, ocr_pages=loaded.ocr_pages),
    )
    return result
