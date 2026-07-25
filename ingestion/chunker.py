"""Semantic-first, recursive-fallback chunker.

Operates within each structural unit produced by structural_split. Small units
pass through whole. Large units are chunked semantically (embedding-based
breakpoint detection) when an embedding function is supplied; otherwise, or if
semantic splitting yields low-confidence breakpoints, we fall back to recursive
character splitting.
"""

from __future__ import annotations

import re
from collections.abc import Awaitable, Callable

from config.settings import get_settings
from ingestion.structural_split import StructuralUnit
from ingestion.types import Chunk

EmbedFn = Callable[[list[str]], Awaitable[list[list[float]]]]

_SENTENCE_RE = re.compile(r"(?<=[\.\?\!;:])\s+(?=[A-Z0-9(])")
_PARA_SPLIT_RE = re.compile(r"\n\s*\n")


# ── Recursive character splitting (pure, testable) ──────────────────────
def recursive_split(text: str, max_chars: int, overlap: int) -> list[str]:
    """Split text into <= max_chars pieces on the coarsest boundary that fits.

    Tries paragraphs, then sentences, then words, then hard character cuts,
    adding a small character overlap between adjacent pieces for continuity.
    """
    text = text.strip()
    if not text:
        return []
    if len(text) <= max_chars:
        return [text]

    # Choose separators from coarse to fine.
    for splitter in (_PARA_SPLIT_RE.split, _SENTENCE_RE.split, str.split):
        parts = [p for p in splitter(text) if p and p.strip()]
        if len(parts) <= 1:
            continue
        return _pack(parts, max_chars, overlap, joiner=" " if splitter is str.split else "\n\n")

    # Last resort: hard slice with overlap.
    return _hard_slice(text, max_chars, overlap)


def _pack(parts: list[str], max_chars: int, overlap: int, joiner: str) -> list[str]:
    chunks: list[str] = []
    current = ""
    for part in parts:
        candidate = f"{current}{joiner}{part}" if current else part
        if len(candidate) <= max_chars:
            current = candidate
            continue
        if current:
            chunks.append(current)
        if len(part) > max_chars:
            # Part itself too big: recurse to a finer separator.
            chunks.extend(recursive_split(part, max_chars, overlap))
            current = ""
        else:
            current = part
    if current:
        chunks.append(current)
    return _apply_overlap(chunks, overlap)


def _hard_slice(text: str, max_chars: int, overlap: int) -> list[str]:
    step = max(1, max_chars - overlap)
    return [text[i : i + max_chars] for i in range(0, len(text), step)]


def _apply_overlap(chunks: list[str], overlap: int) -> list[str]:
    if overlap <= 0 or len(chunks) <= 1:
        return chunks
    result = [chunks[0]]
    for prev, cur in zip(chunks, chunks[1:]):
        tail = prev[-overlap:]
        result.append(f"{tail} {cur}".strip())
    return result


# ── Semantic splitting (embedding-based) ────────────────────────────────
def _sentences(text: str) -> list[str]:
    return [s.strip() for s in _SENTENCE_RE.split(text) if s and s.strip()]


def _cosine_distance(a: list[float], b: list[float]) -> float:
    import numpy as np

    va, vb = np.asarray(a), np.asarray(b)
    denom = float(np.linalg.norm(va) * np.linalg.norm(vb))
    if denom == 0.0:
        return 1.0
    return 1.0 - float(np.dot(va, vb) / denom)


async def _semantic_split(text: str, embed_fn: EmbedFn) -> list[str] | None:
    """Split text at semantic breakpoints. Returns None if not confident."""
    import numpy as np

    settings = get_settings()
    sentences = _sentences(text)
    if len(sentences) < 4:
        return None  # too few sentences to find a meaningful breakpoint

    embeddings = await embed_fn(sentences)
    distances = [
        _cosine_distance(embeddings[i], embeddings[i + 1]) for i in range(len(embeddings) - 1)
    ]
    if not distances:
        return None

    threshold = float(np.percentile(distances, settings.semantic_breakpoint_percentile))
    # Low variance => no meaningful breakpoints; let recursive handle it.
    if threshold <= 0 or float(np.std(distances)) < 1e-4:
        return None

    chunks: list[str] = []
    current: list[str] = [sentences[0]]
    current_len = len(sentences[0])
    for i, dist in enumerate(distances):
        nxt = sentences[i + 1]
        breakpoint_here = dist >= threshold and current_len >= settings.chunk_min_chars
        too_big = current_len + len(nxt) > settings.chunk_max_chars
        if breakpoint_here or too_big:
            chunks.append(" ".join(current))
            current = [nxt]
            current_len = len(nxt)
        else:
            current.append(nxt)
            current_len += len(nxt) + 1
    if current:
        chunks.append(" ".join(current))
    return chunks


# ── Orchestration ───────────────────────────────────────────────────────
async def chunk_units(
    units: list[StructuralUnit], embed_fn: EmbedFn | None = None
) -> list[Chunk]:
    """Turn structural units into ordered chunks with section references."""
    settings = get_settings()
    chunks: list[Chunk] = []
    index = 0

    for unit in units:
        text = unit.text.strip()
        if not text:
            continue

        if len(text) <= settings.chunk_max_chars:
            pieces = [text]
        else:
            pieces = None
            if embed_fn is not None:
                try:
                    pieces = await _semantic_split(text, embed_fn)
                except Exception:
                    pieces = None
            if not pieces:
                pieces = recursive_split(
                    text, settings.chunk_max_chars, settings.chunk_overlap_chars
                )

        for piece in pieces:
            piece = piece.strip()
            if not piece:
                continue
            chunks.append(
                Chunk(
                    content=piece,
                    chunk_index=index,
                    section_reference=unit.section_reference,
                )
            )
            index += 1

    return chunks
