"""Verify citations against the retrieved context set."""

from __future__ import annotations

from uuid import UUID

from generation.schemas import SynthesisResult
from retrieval.schemas import RetrievedChunk


class CitationVerificationError(Exception):
    def __init__(self, invalid_ids: list[UUID]) -> None:
        self.invalid_ids = invalid_ids
        super().__init__(f"citations not in context: {invalid_ids}")


def verify_citations(result: SynthesisResult, context: list[RetrievedChunk]) -> None:
    """Raise CitationVerificationError if any citation chunk_id was not retrieved."""
    allowed = {c.chunk_id for c in context}
    invalid = [cit.chunk_id for cit in result.citations if cit.chunk_id not in allowed]
    if invalid:
        raise CitationVerificationError(invalid)
