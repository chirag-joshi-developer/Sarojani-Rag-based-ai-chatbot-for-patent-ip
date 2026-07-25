"""Reciprocal Rank Fusion for combining ranked lists."""

from __future__ import annotations

from uuid import UUID

from retrieval.schemas import RetrievedChunk

# Standard RRF constant; higher dampens tail ranks.
RRF_K = 60


def reciprocal_rank_fusion(
    *ranked_lists: list[RetrievedChunk],
    k: int = RRF_K,
    top_n: int | None = None,
    list_weights: list[float] | None = None,
) -> list[RetrievedChunk]:
    """Fuse multiple ranked result lists with RRF scores."""
    scores: dict[UUID, float] = {}
    best_row: dict[UUID, RetrievedChunk] = {}

    for list_idx, ranked in enumerate(ranked_lists):
        weight = 1.0
        if list_weights is not None and list_idx < len(list_weights):
            weight = list_weights[list_idx]
        for rank, item in enumerate(ranked, start=1):
            scores[item.chunk_id] = scores.get(item.chunk_id, 0.0) + weight * (
                1.0 / (k + rank)
            )
            if item.chunk_id not in best_row:
                best_row[item.chunk_id] = item

    fused = sorted(scores.items(), key=lambda x: x[1], reverse=True)
    if top_n is not None:
        fused = fused[:top_n]

    out: list[RetrievedChunk] = []
    for chunk_id, score in fused:
        base = best_row[chunk_id]
        out.append(
            base.model_copy(update={"score": score, "retrieval_source": "fused"})
        )
    return out
