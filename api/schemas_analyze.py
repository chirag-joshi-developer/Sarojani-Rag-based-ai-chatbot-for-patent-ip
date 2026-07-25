"""Response model for document analysis upload."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class SimilarCaseOut(BaseModel):
    document_title: str
    chunk_id: str
    score: float | None = None


class AnalyzeDocumentResponse(BaseModel):
    filename: str
    explanation: str = Field(description="Plain-language analysis grounded on upload + corpus RAG")
    characters_read: int
    citations: list[dict[str, Any]] = Field(default_factory=list)
    similar_cases: list[SimilarCaseOut | dict[str, Any]] = Field(
        default_factory=list,
        description="Judgment hits from corpus that may resemble the upload",
    )
    confidence: Literal["high", "medium", "low"] | None = None
    chunks_used: int | None = None
    latency_ms: float | None = None
