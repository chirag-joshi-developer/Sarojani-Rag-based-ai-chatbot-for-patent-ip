"""Retrieval result schemas."""

from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, Field


class RetrievedChunk(BaseModel):
    """One chunk returned from hybrid retrieval (pre- or post-rerank)."""

    chunk_id: UUID
    document_id: UUID
    content: str
    document_title: str
    source_filename: str
    doc_type: str
    section_reference: str | None = None
    contextual_prefix: str | None = None
    score: float = Field(description="Higher is better; meaning depends on stage (RRF or reranker).")
    retrieval_source: str = Field(
        description="vector | lexical | fused | reranked",
    )


class DomainGateResult(BaseModel):
    in_domain: bool
    similarity: float
    threshold: float
    message: str | None = None
