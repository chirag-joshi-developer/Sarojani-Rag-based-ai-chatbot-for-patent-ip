"""Fetch adjacent chunks in the same document for fuller context."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import Chunk, Document
from retrieval.schemas import RetrievedChunk


async def expand_with_neighbors(
    session: AsyncSession,
    chunks: list[RetrievedChunk],
    *,
    min_score: float,
    neighbors_after: int = 2,
) -> list[RetrievedChunk]:
    """Append the next chunk(s) after hits whose rerank score meets min_score."""
    if not chunks or neighbors_after <= 0:
        return chunks

    seen: set[UUID] = {c.chunk_id for c in chunks}
    out: list[RetrievedChunk] = list(chunks)

    for base in chunks:
        if base.score < min_score:
            continue
        row = (
            await session.execute(
                select(Chunk.chunk_index).where(Chunk.id == base.chunk_id).limit(1)
            )
        ).scalar_one_or_none()
        if row is None:
            continue
        chunk_index = int(row)
        for offset in range(1, neighbors_after + 1):
            nxt = (
                await session.execute(
                    select(
                        Chunk.id,
                        Chunk.document_id,
                        Chunk.content,
                        Chunk.section_reference,
                        Chunk.contextual_prefix,
                        Document.title,
                        Document.source_filename,
                        Document.doc_type,
                    )
                    .join(Document, Chunk.document_id == Document.id)
                    .where(
                        Chunk.document_id == base.document_id,
                        Chunk.chunk_index == chunk_index + offset,
                    )
                    .limit(1)
                )
            ).one_or_none()
            if nxt is None or nxt.id in seen:
                continue
            seen.add(nxt.id)
            out.append(
                RetrievedChunk(
                    chunk_id=nxt.id,
                    document_id=nxt.document_id,
                    content=nxt.content,
                    document_title=nxt.title,
                    source_filename=nxt.source_filename,
                    doc_type=nxt.doc_type.value
                    if hasattr(nxt.doc_type, "value")
                    else str(nxt.doc_type),
                    section_reference=nxt.section_reference,
                    contextual_prefix=nxt.contextual_prefix,
                    score=base.score * (0.98 - 0.02 * offset),
                    retrieval_source="neighbor",
                )
            )
    return out
