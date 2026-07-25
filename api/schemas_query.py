"""HTTP API request/response models."""

from __future__ import annotations

from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field


class QueryRequest(BaseModel):
    question: str = Field(
        ...,
        description="Question about Indian IP or patent law",
        examples=["What does Section 3(k) exclude from patentability?"],
        min_length=3,
        max_length=4000,
    )


class CitationOut(BaseModel):
    chunk_id: UUID
    document_title: str
    section_or_case_ref: str | None = None


class TopResultOut(BaseModel):
    """Retrieval preview when the model is not confident (helps user judge sources)."""

    document_title: str
    section_reference: str | None = None
    score: float
    snippet: str = Field(description="Short excerpt from the retrieved chunk")


class QueryResponse(BaseModel):
    refused: bool = Field(description="True if out-of-domain or blocked by security")
    answer: str | None = Field(description="Grounded answer with disclaimer appended")
    citations: list[CitationOut | dict[str, Any]] = Field(default_factory=list)
    confidence: Literal["high", "medium", "low"] | None = None
    top_results: list[TopResultOut | dict[str, Any]] = Field(
        default_factory=list,
        description="Top retrieval hits (shown when confidence is low)",
    )
    reason: str | None = Field(default=None, description="Refusal or error reason")
    domain_similarity: float | None = None
    chunks_used: int | None = None
    latency_ms: float | None = None
    error: str | None = None
