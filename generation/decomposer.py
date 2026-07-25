"""Query decomposition (cheap model)."""

from __future__ import annotations

from generation.llm_client import LLMClient
from generation.prompts import DECOMPOSE_SYSTEM
from generation.schemas import DecomposeResult
from config.settings import get_settings


async def decompose_query(question: str, llm: LLMClient) -> DecomposeResult:
    settings = get_settings()
    return await llm.complete_structured(
        system=DECOMPOSE_SYSTEM,
        user=f"Question:\n{question}",
        response_model=DecomposeResult,
        model=settings.llm_model_cheap,
        max_tokens=256,
    )
