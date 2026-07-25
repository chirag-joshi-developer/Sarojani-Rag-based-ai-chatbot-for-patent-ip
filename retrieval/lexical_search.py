"""Postgres full-text (tsvector) search with ts_rank."""

from __future__ import annotations

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from config.settings import get_settings
from db.models import Chunk, Document
from retrieval.schemas import RetrievedChunk


async def lexical_search(
    session: AsyncSession,
    query: str,
    top_k: int | None = None,
) -> list[RetrievedChunk]:
    """BM25-style search using generated tsv column and ts_rank."""
    settings = get_settings()
    top_k = top_k or settings.retrieval_top_k
    query = query.strip()
    if not query:
        return []

    tsquery = func.plainto_tsquery("english", query)
    rank = func.ts_rank(Chunk.tsv, tsquery).label("rank")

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
            rank,
        )
        .join(Document, Chunk.document_id == Document.id)
        .where(Chunk.tsv.op("@@")(tsquery))
        .order_by(rank.desc())
        .limit(top_k)
    )
    rows = (await session.execute(stmt)).all()
    return [
        RetrievedChunk(
            chunk_id=row.id,
            document_id=row.document_id,
            content=row.content,
            document_title=row.title,
            source_filename=row.source_filename,
            doc_type=row.doc_type.value if hasattr(row.doc_type, "value") else str(row.doc_type),
            section_reference=row.section_reference,
            contextual_prefix=row.contextual_prefix,
            score=float(row.rank),
            retrieval_source="lexical",
        )
        for row in rows
    ]
