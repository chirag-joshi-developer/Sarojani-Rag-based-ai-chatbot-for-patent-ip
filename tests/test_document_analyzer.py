"""Tests for RAG document analysis helpers."""

from uuid import uuid4

from generation.document_analyzer import build_retrieval_query, pick_similar_cases
from retrieval.schemas import RetrievedChunk


def _chunk(title: str, doc_type: str, score: float) -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id=uuid4(),
        document_id=uuid4(),
        content="holdings on patentability",
        document_title=title,
        source_filename="x.pdf",
        doc_type=doc_type,
        score=score,
        retrieval_source="reranked",
    )


def test_build_retrieval_query_expands_ip() -> None:
    q = build_retrieval_query("what is ip in this order")
    assert "intellectual property" in q.lower()


def test_pick_similar_cases_dedupes_judgments() -> None:
    chunks = [
        _chunk("Alpha v. Beta", "judgment", 0.9),
        _chunk("Alpha v. Beta", "judgment", 0.85),
        _chunk("Gamma v. Delta", "judgment", 0.5),
        _chunk("Patents Act", "act", 0.99),
    ]
    similar = pick_similar_cases(chunks, limit=2, min_score=0.2)
    assert len(similar) == 2
    assert similar[0]["document_title"] == "Alpha v. Beta"
