"""Tests for citation verification gate."""

from uuid import uuid4

import pytest

from generation.citation_verifier import CitationVerificationError, verify_citations
from generation.schemas import Citation, SynthesisResult
from retrieval.schemas import RetrievedChunk


def _chunk() -> RetrievedChunk:
    cid = uuid4()
    return RetrievedChunk(
        chunk_id=cid,
        document_id=uuid4(),
        content="Section 3(k) bars computer programs per se.",
        document_title="Patents Act",
        source_filename="act.pdf",
        doc_type="act",
        score=1.0,
        retrieval_source="vector",
    )


def test_verify_accepts_valid_citation() -> None:
    c = _chunk()
    result = SynthesisResult(
        answer="x",
        citations=[
            Citation(chunk_id=c.chunk_id, document_title=c.document_title, section_or_case_ref="3(k)")
        ],
        confidence="high",
    )
    verify_citations(result, [c])


def test_verify_rejects_fabricated_citation() -> None:
    c = _chunk()
    result = SynthesisResult(
        answer="x",
        citations=[Citation(chunk_id=uuid4(), document_title="Fake", section_or_case_ref=None)],
        confidence="high",
    )
    with pytest.raises(CitationVerificationError):
        verify_citations(result, [c])
