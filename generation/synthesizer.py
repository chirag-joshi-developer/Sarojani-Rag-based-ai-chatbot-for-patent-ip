"""Answer synthesis with gpt-4o structured output."""

from __future__ import annotations

from generation.llm_client import LLMClient
from generation.prompts import SYSTEM_INSTRUCTIONS, build_synthesis_user, format_context_block
from generation.schemas import SynthesisResult
from retrieval.schemas import RetrievedChunk
from config.settings import get_settings


async def synthesize_answer(
    question: str,
    chunks: list[RetrievedChunk],
    llm: LLMClient,
) -> SynthesisResult:
    settings = get_settings()
    context = format_context_block(chunks)
    user = build_synthesis_user(context, question)
    return await llm.complete_structured(
        system=SYSTEM_INSTRUCTIONS,
        user=user,
        response_model=SynthesisResult,
        model=settings.llm_model_synthesis,
    )
