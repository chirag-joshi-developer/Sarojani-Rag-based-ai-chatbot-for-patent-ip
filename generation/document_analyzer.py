"""RAG-backed analysis of user-uploaded PDF/Word documents."""

from __future__ import annotations

import time
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from config.settings import get_settings
from generation.citation_verifier import CitationVerificationError, verify_citations
from generation.llm_client import LLMClient
from generation.prompts import (
    DOCUMENT_ANALYSIS_SYSTEM,
    build_document_analysis_user,
    format_context_block,
)
from generation.schemas import SynthesisResult
from retrieval.hybrid import hybrid_retrieve
from retrieval.ip_query import expand_ip_law_query
from retrieval.schemas import RetrievedChunk
from security.output_filter import filter_output


def build_retrieval_query(document_text: str, *, max_chars: int = 1800) -> str:
    compact = " ".join(document_text.split())
    excerpt = compact[:max_chars] if len(compact) > max_chars else compact
    return expand_ip_law_query(excerpt)


def pick_similar_cases(
    chunks: list[RetrievedChunk],
    *,
    limit: int = 2,
    min_score: float | None = None,
) -> list[dict[str, Any]]:
    """Top judgment hits from retrieval (distinct case titles)."""
    settings = get_settings()
    floor = min_score if min_score is not None else settings.retrieval_expand_min_score
    primary = [
        c
        for c in chunks
        if c.doc_type == "judgment" and c.retrieval_source != "neighbor"
    ]
    primary.sort(key=lambda c: c.score, reverse=True)
    seen: set[str] = set()
    out: list[dict[str, Any]] = []
    for c in primary:
        if c.score < floor:
            continue
        title = c.document_title.strip()
        if not title or title in seen:
            continue
        seen.add(title)
        out.append(
            {
                "document_title": title,
                "chunk_id": str(c.chunk_id),
                "score": round(c.score, 4),
            }
        )
        if len(out) >= limit:
            break
    return out


async def _synthesize_upload(
    llm: LLMClient,
    *,
    filename: str,
    uploaded_text: str,
    chunks: list[RetrievedChunk],
) -> SynthesisResult:
    settings = get_settings()
    ctx = format_context_block(chunks)
    user = build_document_analysis_user(
        filename=filename,
        uploaded_text=uploaded_text,
        retrieved_context=ctx,
    )
    return await llm.complete_structured(
        system=DOCUMENT_ANALYSIS_SYSTEM,
        user=user,
        response_model=SynthesisResult,
        model=settings.llm_model_synthesis,
    )


async def analyze_uploaded_document_rag(
    session: AsyncSession,
    llm: LLMClient,
    *,
    filename: str,
    document_text: str,
) -> dict[str, Any]:
    start = time.perf_counter()
    retrieval_q = build_retrieval_query(document_text)
    chunks = await hybrid_retrieve(session, retrieval_q, llm, route="both")
    similar_cases = pick_similar_cases(chunks, limit=2)

    if not chunks:
        answer = filter_output(
            "I read your document but could not retrieve matching material from the IP law corpus. "
            "The upload alone does not give enough grounded legal context for a reliable cross-reference."
        )
        return {
            "explanation": answer,
            "citations": [],
            "similar_cases": [],
            "confidence": "low",
            "chunks_used": 0,
            "latency_ms": round((time.perf_counter() - start) * 1000, 2),
        }

    synthesis: SynthesisResult | None = None
    for _attempt in range(2):
        try:
            synthesis = await _synthesize_upload(
                llm,
                filename=filename,
                uploaded_text=document_text,
                chunks=chunks,
            )
            verify_citations(synthesis, chunks)
            break
        except CitationVerificationError:
            synthesis = None

    if synthesis is None:
        answer = filter_output(
            "Your document was read and the corpus was searched, but I could not produce a fully "
            "verified grounded explanation. Try a shorter or text-based file, or ask a focused question in the chat."
        )
        return {
            "explanation": answer,
            "citations": [],
            "similar_cases": similar_cases,
            "confidence": "low",
            "chunks_used": len(chunks),
            "latency_ms": round((time.perf_counter() - start) * 1000, 2),
        }

    answer = filter_output(synthesis.answer)
    return {
        "explanation": answer,
        "citations": [c.model_dump(mode="json") for c in synthesis.citations],
        "similar_cases": similar_cases,
        "confidence": synthesis.confidence,
        "chunks_used": len(chunks),
        "latency_ms": round((time.perf_counter() - start) * 1000, 2),
    }
