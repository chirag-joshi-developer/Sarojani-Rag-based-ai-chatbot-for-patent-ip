"""Tests for the recursive-fallback chunker (semantic path needs embeddings)."""

import pytest

from config.settings import get_settings
from ingestion.chunker import chunk_units, recursive_split
from ingestion.structural_split import StructuralUnit


def test_short_text_single_chunk() -> None:
    out = recursive_split("short text", max_chars=100, overlap=10)
    assert out == ["short text"]


def test_long_text_is_split_under_max() -> None:
    para = "This is a sentence. " * 200  # ~4000 chars
    out = recursive_split(para, max_chars=500, overlap=50)
    assert len(out) > 1
    assert all(len(c) <= 500 + 50 for c in out)  # allow overlap slack


def test_split_prefers_paragraph_boundaries() -> None:
    text = "Para one content.\n\nPara two content.\n\nPara three content."
    out = recursive_split(text, max_chars=25, overlap=0)
    assert len(out) >= 3


@pytest.mark.asyncio
async def test_chunk_units_assigns_sequential_indices() -> None:
    settings = get_settings()
    big = "Sentence here. " * (settings.chunk_max_chars // 10)
    units = [
        StructuralUnit(text="Small unit one.", section_reference="Section 1"),
        StructuralUnit(text=big, section_reference="Section 2"),
    ]
    chunks = await chunk_units(units, embed_fn=None)  # no embeddings -> recursive
    assert [c.chunk_index for c in chunks] == list(range(len(chunks)))
    assert chunks[0].section_reference == "Section 1"
    assert chunks[-1].section_reference == "Section 2"


@pytest.mark.asyncio
async def test_chunk_units_skips_empty() -> None:
    units = [StructuralUnit(text="   ", section_reference=None)]
    assert await chunk_units(units, embed_fn=None) == []
