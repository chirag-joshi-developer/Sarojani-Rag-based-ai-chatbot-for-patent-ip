"""Tests for Reciprocal Rank Fusion."""

from uuid import uuid4

from retrieval.fusion import reciprocal_rank_fusion
from retrieval.schemas import RetrievedChunk


def _chunk(rank_label: str, score: float) -> RetrievedChunk:
    uid = uuid4()
    return RetrievedChunk(
        chunk_id=uid,
        document_id=uuid4(),
        content=f"body {rank_label}",
        document_title=f"Doc {rank_label}",
        source_filename=f"{rank_label}.pdf",
        doc_type="judgment",
        score=score,
        retrieval_source="vector",
    )


def test_rrf_promotes_items_in_both_lists() -> None:
    a = _chunk("a", 0.9)
    b = _chunk("b", 0.8)
    c = _chunk("c", 0.7)
    list1 = [a, b]
    list2 = [b, c]
    fused = reciprocal_rank_fusion(list1, list2, top_n=3)
    ids = [f.chunk_id for f in fused]
    assert b.chunk_id in ids
    assert ids[0] == b.chunk_id  # b ranked 2nd and 1st -> best RRF


def test_rrf_respects_top_n() -> None:
    items = [_chunk(str(i), float(i)) for i in range(5)]
    fused = reciprocal_rank_fusion(items, top_n=2)
    assert len(fused) == 2
    assert all(h.retrieval_source == "fused" for h in fused)
