"""Cross-encoder reranking (local BGE or Cohere API)."""

from __future__ import annotations

from functools import lru_cache

from config.settings import get_settings
from observability.logging import get_logger
from retrieval.schemas import RetrievedChunk

logger = get_logger(__name__)

LOCAL_RERANKER_MODEL = "BAAI/bge-reranker-base"


def warmup_reranker() -> None:
    """Load cross-encoder once at startup to avoid first-query latency."""
    if get_settings().reranker_provider != "local":
        return
    try:
        _local_reranker()
        logger.info("local reranker warmed up", extra={"model": LOCAL_RERANKER_MODEL})
    except Exception as exc:
        logger.warning("reranker warmup failed: %s", exc)


@lru_cache(maxsize=1)
def _local_reranker():
    from sentence_transformers import CrossEncoder

    return CrossEncoder(LOCAL_RERANKER_MODEL)


def _pair_text(chunk: RetrievedChunk) -> str:
    prefix = chunk.contextual_prefix or ""
    body = chunk.content[:2000]
    return f"{prefix}\n{body}".strip()


async def rerank(
    query: str,
    candidates: list[RetrievedChunk],
    top_n: int | None = None,
) -> list[RetrievedChunk]:
    """Rerank fused candidates; returns top_n by cross-encoder score."""
    settings = get_settings()
    top_n = top_n or settings.rerank_top_n
    if not candidates:
        return []
    if len(candidates) <= top_n and settings.reranker_provider == "local":
        # Still score for ordering consistency when small set.
        pass

    if settings.reranker_provider == "cohere":
        return await _rerank_cohere(query, candidates, top_n, settings.cohere_api_key)

    return _rerank_local(query, candidates, top_n)


def _rerank_local(query: str, candidates: list[RetrievedChunk], top_n: int) -> list[RetrievedChunk]:
    model = _local_reranker()
    pairs = [(query, _pair_text(c)) for c in candidates]
    scores = model.predict(pairs)
    scored = sorted(
        zip(candidates, scores, strict=True),
        key=lambda x: float(x[1]),
        reverse=True,
    )[:top_n]
    return [
        c.model_copy(update={"score": float(s), "retrieval_source": "reranked"})
        for c, s in scored
    ]


async def _rerank_cohere(
    query: str,
    candidates: list[RetrievedChunk],
    top_n: int,
    api_key: str,
) -> list[RetrievedChunk]:
    if not api_key:
        logger.warning("COHERE_API_KEY missing; falling back to local reranker")
        return _rerank_local(query, candidates, top_n)

    import cohere

    client = cohere.AsyncClient(api_key=api_key)
    docs = [_pair_text(c) for c in candidates]
    resp = await client.rerank(model="rerank-english-v3.0", query=query, documents=docs, top_n=top_n)
    out: list[RetrievedChunk] = []
    for hit in resp.results:
        c = candidates[hit.index]
        out.append(
            c.model_copy(update={"score": float(hit.relevance_score), "retrieval_source": "reranked"})
        )
    return out
