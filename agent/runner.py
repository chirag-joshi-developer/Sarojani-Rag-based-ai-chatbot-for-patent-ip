"""End-to-end query pipeline (LangGraph wiring + direct runner)."""

from __future__ import annotations

import asyncio
import time
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from config.settings import get_settings
from generation.citation_verifier import CitationVerificationError, verify_citations
from generation.decomposer import decompose_query
from generation.faq_definitions import get_faq_definition
from generation.llm_client import LLMClient
from generation.schemas import SynthesisResult
from generation.synthesizer import synthesize_answer
from observability.metrics import metrics
from observability.langsmith_setup import configure_langsmith_tracing
from observability.tracing import traced
from retrieval.domain_gate import check_domain
from retrieval.hybrid import Route, hybrid_retrieve
from retrieval.ip_query import expand_ip_law_query
from retrieval.schemas import RetrievedChunk
from security.injection_detector import InjectionDetectedError, check_injection
from security.output_filter import filter_output
from security.pii_redactor import redact_pii
from security.sanitizer import sanitize_input
from caching.semantic_cache import get_semantic_cached, set_semantic_cached


INSUFFICIENT_MSG = (
    "I do not have enough grounded information in the corpus to answer this question reliably."
)


def _top_results_preview(chunks: list[RetrievedChunk], n: int = 2) -> list[dict[str, Any]]:
    primary = [c for c in chunks if c.retrieval_source != "neighbor"]
    pool = primary if primary else list(chunks)
    pool = sorted(pool, key=lambda c: c.score, reverse=True)[:n]
    out: list[dict[str, Any]] = []
    for c in pool:
        snippet = c.content.strip().replace("\n", " ")
        if len(snippet) > 420:
            snippet = snippet[:417] + "..."
        out.append(
            {
                "document_title": c.document_title,
                "section_reference": c.section_reference,
                "score": round(c.score, 4),
                "snippet": snippet,
            }
        )
    return out


def _maybe_top_results(chunks: list[RetrievedChunk], confidence: str | None) -> list[dict[str, Any]]:
    if confidence == "low" and chunks:
        return _top_results_preview(chunks, n=2)
    return []


@traced("domain_gate")
async def _gate(question: str, llm: LLMClient):
    return await check_domain(question, llm)


@traced("retrieve")
async def _retrieve(session: AsyncSession, question: str, llm: LLMClient, route: Route):
    return await hybrid_retrieve(session, question, llm, route=route)


@traced("synthesize")
async def _synthesize(question: str, chunks: list[RetrievedChunk], llm: LLMClient):
    return await synthesize_answer(question, chunks, llm)


def _faq_response(safe_q: str, start: float) -> dict[str, Any] | None:
    text = get_faq_definition(safe_q)
    if text is None:
        return None
    answer = filter_output(text)
    return {
        "refused": False,
        "answer": answer,
        "citations": [],
        "confidence": "medium",
        "top_results": [],
        "disclaimer": answer.split("\n\n")[-1] if "not legal advice" in answer.lower() else None,
        "latency_ms": round((time.perf_counter() - start) * 1000, 2),
    }


async def _run_query_impl(session: AsyncSession, question: str, llm: LLMClient) -> dict[str, Any]:
    metrics.query_total += 1
    start = time.perf_counter()

    try:
        clean = sanitize_input(question)
        check_injection(clean)
        redacted = redact_pii(clean)
        safe_q = redacted.text
        retrieval_q = expand_ip_law_query(safe_q)

        gate = await _gate(retrieval_q, llm)
        if not gate.in_domain:
            metrics.query_refused_domain += 1
            return {
                "refused": True,
                "reason": gate.message or "out_of_domain",
                "domain_similarity": gate.similarity,
                "answer": None,
                "citations": [],
                "confidence": None,
                "disclaimer": None,
            }

        faq_out = _faq_response(safe_q, start)
        if faq_out is not None:
            metrics.query_success += 1
            return faq_out

        q_emb = await llm.embed_one(retrieval_q)
        cached = await get_semantic_cached(q_emb, normalized_question=safe_q)
        if cached is not None:
            metrics.query_success += 1
            return cached

        decomp = await decompose_query(retrieval_q, llm)
        route: Route = decomp.route
        search_q = retrieval_q
        if decomp.sub_questions:
            search_q = " ".join(decomp.sub_questions[:3])

        chunks = await _retrieve(session, search_q, llm, route)
        if not chunks:
            metrics.query_success += 1
            out = {
                "refused": False,
                "answer": INSUFFICIENT_MSG,
                "citations": [],
                "confidence": "low",
                "disclaimer": filter_output(""),
            }
            await set_semantic_cached(q_emb, out, normalized_question=safe_q)
            return out

        synthesis: SynthesisResult | None = None
        for attempt in range(2):
            try:
                synthesis = await _synthesize(safe_q, chunks, llm)
                verify_citations(synthesis, chunks)
                break
            except CitationVerificationError:
                metrics.citation_verify_failures += 1
                if attempt == 1:
                    synthesis = None
                    break

        if synthesis is None:
            metrics.query_success += 1
            faq_out = _faq_response(safe_q, start)
            if faq_out is not None:
                return faq_out
            out = {
                "refused": False,
                "answer": INSUFFICIENT_MSG,
                "citations": [],
                "confidence": "low",
                "top_results": _top_results_preview(chunks, n=2),
                "disclaimer": filter_output(""),
            }
            await set_semantic_cached(q_emb, out, normalized_question=safe_q)
            return out

        answer = filter_output(synthesis.answer)
        conf = synthesis.confidence
        if conf == "low":
            faq_out = _faq_response(safe_q, start)
            if faq_out is not None:
                metrics.query_success += 1
                return faq_out
        out = {
            "refused": False,
            "answer": answer,
            "citations": [c.model_dump(mode="json") for c in synthesis.citations],
            "confidence": conf,
            "top_results": _maybe_top_results(chunks, conf),
            "disclaimer": answer.split("\n\n")[-1] if "not legal advice" in answer.lower() else None,
            "chunks_used": len(chunks),
            "latency_ms": round((time.perf_counter() - start) * 1000, 2),
        }
        await set_semantic_cached(q_emb, out, normalized_question=safe_q)
        metrics.query_success += 1
        return out

    except (InjectionDetectedError, ValueError) as exc:
        metrics.query_errors += 1
        return {"refused": True, "reason": str(exc), "answer": None, "citations": []}
    except asyncio.TimeoutError:
        metrics.query_errors += 1
        return {"refused": False, "error": "request_timeout", "answer": INSUFFICIENT_MSG, "citations": []}
    except Exception:
        metrics.query_errors += 1
        return {"refused": False, "error": "internal_error", "answer": INSUFFICIENT_MSG, "citations": []}


def _traceable_query(fn):
    settings = get_settings()
    if not settings.langchain_tracing_v2 or not settings.langchain_api_key:
        return fn
    try:
        from langsmith.run_helpers import traceable

        return traceable(name="sarojani_query", run_type="chain")(fn)
    except Exception:
        return fn


@_traceable_query
async def run_query(session: AsyncSession, question: str, llm: LLMClient) -> dict[str, Any]:
    """Run the full RAG pipeline and return a JSON-serializable response."""
    configure_langsmith_tracing()
    return await _run_query_impl(session, question, llm)
