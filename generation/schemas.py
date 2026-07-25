"""Structured LLM output schemas."""

from __future__ import annotations

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


class Citation(BaseModel):
    chunk_id: UUID = Field(description="UUID of the retrieved chunk being cited")
    document_title: str = Field(description="Title of the source document")
    section_or_case_ref: str | None = Field(
        default=None,
        description="Section number, case citation, or structural reference",
    )


class SynthesisResult(BaseModel):
    answer: str = Field(description="Grounded answer using only retrieved context")
    citations: list[Citation] = Field(default_factory=list)
    confidence: Literal["high", "medium", "low"] = Field(
        description="Self-assessed grounding confidence"
    )


class DecomposeResult(BaseModel):
    sub_questions: list[str] = Field(
        default_factory=list,
        description="0-3 focused sub-questions; empty if the query needs no decomposition",
    )
    route: Literal["acts", "judgments", "both"] = Field(
        default="both",
        description="Which corpus slice to prioritize",
    )
