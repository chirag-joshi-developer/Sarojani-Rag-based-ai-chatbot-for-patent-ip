"""LangGraph agent state."""

from __future__ import annotations

from typing import Literal, TypedDict

from generation.schemas import SynthesisResult
from retrieval.schemas import DomainGateResult, RetrievedChunk


class AgentState(TypedDict, total=False):
    question: str
    sanitized_question: str
    domain: DomainGateResult
    route: Literal["acts", "judgments", "both"]
    sub_questions: list[str]
    chunks: list[RetrievedChunk]
    synthesis: SynthesisResult
    final_answer: str
    refused: bool
    error: str | None
