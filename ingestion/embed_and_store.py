"""Embedding and idempotent storage.

Embeds `contextual_prefix + content` in batches with text-embedding-3-small,
then UPSERTs documents (on source_filename) and chunks (on content_hash) so
re-running ingestion never duplicates rows.
"""

from __future__ import annotations

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from config.settings import get_settings
from db.models import Chunk as ChunkModel
from db.models import Document, IngestionStatus
from generation.llm_client import LLMClient
from ingestion.metadata import DocumentMetadata
from ingestion.types import Chunk
from observability.logging import get_logger, log_extra

logger = get_logger(__name__)


def _embed_text(chunk: Chunk) -> str:
    if chunk.contextual_prefix:
        return f"{chunk.contextual_prefix}\n\n{chunk.content}"
    return chunk.content


async def embed_chunks(chunks: list[Chunk], llm: LLMClient) -> None:
    """Populate `embedding` on each chunk in batches (in place)."""
    settings = get_settings()
    batch_size = settings.embedding_batch_size
    for start in range(0, len(chunks), batch_size):
        batch = chunks[start : start + batch_size]
        vectors = await llm.embed([_embed_text(c) for c in batch])
        for chunk, vector in zip(batch, vectors):
            chunk.embedding = vector
    logger.info("embedded chunks", extra=log_extra(count=len(chunks)))


async def upsert_document(
    session: AsyncSession,
    metadata: DocumentMetadata,
    source_filename: str,
    *,
    is_scanned: bool,
    ingestion_status: IngestionStatus,
):
    """UPSERT a document row on source_filename; returns the persisted row's id."""
    insert_values = {
        "title": metadata.title,
        "doc_type": metadata.doc_type,
        "court": metadata.court,
        "citation": metadata.citation,
        "document_date": metadata.document_date,
        "source_filename": source_filename,
        "jurisdiction": metadata.jurisdiction,
        "is_scanned": is_scanned,
        "ingestion_status": ingestion_status,
    }
    # On re-ingest: only overwrite optional metadata when we parsed a value.
    update_values: dict = {
        "title": metadata.title,
        "doc_type": metadata.doc_type,
        "is_scanned": is_scanned,
        "ingestion_status": ingestion_status,
    }
    if metadata.court is not None:
        update_values["court"] = metadata.court
    if metadata.citation is not None:
        update_values["citation"] = metadata.citation
    if metadata.document_date is not None:
        update_values["document_date"] = metadata.document_date
    if metadata.jurisdiction is not None:
        update_values["jurisdiction"] = metadata.jurisdiction

    stmt = (
        insert(Document)
        .values(**insert_values)
        .on_conflict_do_update(
            index_elements=[Document.source_filename],
            set_=update_values,
        )
        .returning(Document.id)
    )
    result = await session.execute(stmt)
    await session.flush()
    return result.scalar_one()


async def upsert_chunks(session: AsyncSession, document_id, chunks: list[Chunk]) -> int:
    """UPSERT chunks on content_hash. Returns count of chunks written."""
    written = 0
    for chunk in chunks:
        if chunk.content_hash is None:
            continue
        stmt = (
            insert(ChunkModel)
            .values(
                document_id=document_id,
                content=chunk.content,
                content_hash=chunk.content_hash,
                section_reference=chunk.section_reference,
                chunk_index=chunk.chunk_index,
                embedding=chunk.embedding,
                contextual_prefix=chunk.contextual_prefix,
            )
            .on_conflict_do_update(
                index_elements=[ChunkModel.content_hash],
                set_={
                    "document_id": document_id,
                    "content": chunk.content,
                    "section_reference": chunk.section_reference,
                    "chunk_index": chunk.chunk_index,
                    "embedding": chunk.embedding,
                    "contextual_prefix": chunk.contextual_prefix,
                },
            )
        )
        await session.execute(stmt)
        written += 1
    await session.flush()
    return written
