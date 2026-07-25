"""Hybrid retrieve: embed query -> vector + lexical -> RRF -> rerank."""

from __future__ import annotations

from typing import Literal

from sqlalchemy.ext.asyncio import AsyncSession

from caching.embedding_cache import get_cached_embedding, set_cached_embedding
from config.settings import get_settings
from generation.llm_client import LLMClient
from retrieval.fusion import reciprocal_rank_fusion
from retrieval.lexical_search import lexical_search
from retrieval.neighbors import expand_with_neighbors
from retrieval.reranker import rerank
from retrieval.schemas import RetrievedChunk
from retrieval.vector_search import vector_search

Route = Literal["acts", "judgments", "both"]


def _filter_route(chunks: list[RetrievedChunk], route: Route) -> list[RetrievedChunk]:
    if route == "both":
        return chunks
    if route == "acts":
        allowed = {"act", "rule", "policy"}
    else:
        allowed = {"judgment"}
    return [c for c in chunks if c.doc_type in allowed]


async def _embed_query(query: str, llm: LLMClient) -> list[float]:
    cached = await get_cached_embedding(query)
    if cached is not None:
        from observability.metrics import metrics

        metrics.cache_hits_embedding += 1
        return cached
    vec = await llm.embed_one(query)
    await set_cached_embedding(query, vec)
    return vec


async def hybrid_retrieve(
    session: AsyncSession,
    query: str,
    llm: LLMClient,
    *,
    top_k: int | None = None,
    rerank_top_n: int | None = None,
    route: Route = "both",
) -> list[RetrievedChunk]:
    """Full hybrid retrieval pipeline for one query string."""
    settings = get_settings()
    top_k = top_k or settings.retrieval_top_k
    rerank_top_n = rerank_top_n or settings.rerank_top_n

    query = query.strip()
    if not query:
        return []

    q_emb = await _embed_query(query, llm)
    vector_hits = await vector_search(session, q_emb, top_k=top_k)
    lexical_hits = await lexical_search(session, query, top_k=top_k)
    fused = reciprocal_rank_fusion(
        vector_hits,
        lexical_hits,
        top_n=top_k,
        list_weights=[1.0, settings.rrf_lexical_weight],
    )
    fused = _filter_route(fused, route)
    ranked = await rerank(query, fused, top_n=rerank_top_n)
    return await expand_with_neighbors(
        session,
        ranked,
        min_score=settings.retrieval_expand_min_score,
        neighbors_after=settings.retrieval_neighbor_chunks,
    )
