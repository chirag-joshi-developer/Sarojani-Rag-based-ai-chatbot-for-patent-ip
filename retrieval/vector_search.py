"""Cosine similarity vector search over pgvector."""

from __future__ import annotations

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from config.settings import get_settings
from db.models import Chunk, Document
from retrieval.schemas import RetrievedChunk


async def vector_search(
    session: AsyncSession,
    query_embedding: list[float],
    top_k: int | None = None,
) -> list[RetrievedChunk]:
    """Top-k chunks by cosine similarity (1 - cosine distance)."""
    settings = get_settings()
    top_k = top_k or settings.retrieval_top_k
    # SET does not accept bind params under asyncpg; value comes from trusted config int.
    ef_search = int(settings.hnsw_ef_search)
    await session.execute(text(f"SET LOCAL hnsw.ef_search = {ef_search}"))

    distance = Chunk.embedding.cosine_distance(query_embedding)
    similarity = (1 - distance).label("similarity")

    stmt = (
        select(
            Chunk.id,
            Chunk.document_id,
            Chunk.content,
            Chunk.section_reference,
            Chunk.contextual_prefix,
            Document.title,
            Document.source_filename,
            Document.doc_type,
            similarity,
        )
        .join(Document, Chunk.document_id == Document.id)
        .where(Chunk.embedding.is_not(None))
        .order_by(distance)
        .limit(top_k)
    )
    rows = (await session.execute(stmt)).all()
    results: list[RetrievedChunk] = []
    for row in rows:
        results.append(
            RetrievedChunk(
                chunk_id=row.id,
                document_id=row.document_id,
                content=row.content,
                document_title=row.title,
                source_filename=row.source_filename,
                doc_type=row.doc_type.value if hasattr(row.doc_type, "value") else str(row.doc_type),
                section_reference=row.section_reference,
                contextual_prefix=row.contextual_prefix,
                score=float(row.similarity),
                retrieval_source="vector",
            )
        )
    return results
