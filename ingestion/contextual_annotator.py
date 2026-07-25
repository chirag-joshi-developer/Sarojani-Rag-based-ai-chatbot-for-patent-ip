"""Contextual retrieval annotation.

For each chunk, generate a short prefix situating it within its document
(e.g. "This is from the Delhi High Court judgment in X v. Y regarding Section
3(k) patentability of software"). The prefix is stored separately in
`contextual_prefix` and later embedded together with the chunk content.

Annotations are cached in Redis keyed by content hash so re-running ingestion
does not re-spend LLM calls on unchanged chunks.
"""

from __future__ import annotations

from caching.redis_client import get_cached_annotation, set_cached_annotation
from config.settings import get_settings
from generation.llm_client import LLMClient
from ingestion.hashing import content_hash
from ingestion.types import Chunk
from observability.logging import get_logger, log_extra

logger = get_logger(__name__)

_SYSTEM = (
    "You situate a chunk of an Indian legal document within its source. "
    "Given a brief document summary and one chunk, write a single concise "
    "sentence (max 40 words) stating what the chunk is and where it comes from: "
    "the document title/type, court or authority if applicable, and the section, "
    "clause, or issue it addresses. Output only that sentence, no preamble."
)


def _build_document_summary(title: str, doc_type: str, full_text: str, max_chars: int = 1500) -> str:
    """A compact context window: title/type plus the document's opening text."""
    head = full_text[:max_chars]
    return f"Document title: {title}\nDocument type: {doc_type}\n\nOpening text:\n{head}"


async def annotate_chunks(
    chunks: list[Chunk],
    *,
    title: str,
    doc_type: str,
    document_text: str,
    llm: LLMClient,
) -> list[Chunk]:
    """Populate content_hash and contextual_prefix on each chunk in place."""
    settings = get_settings()
    doc_summary = _build_document_summary(title, doc_type, document_text)

    cache_hits = 0
    for chunk in chunks:
        chunk.content_hash = content_hash(chunk.content)

        cached = await get_cached_annotation(chunk.content_hash)
        if cached is not None:
            chunk.contextual_prefix = cached
            cache_hits += 1
            continue

        section_hint = f"\nSection reference: {chunk.section_reference}" if chunk.section_reference else ""
        user = (
            f"{doc_summary}{section_hint}\n\n"
            f"Chunk:\n{chunk.content[:2000]}\n\n"
            "Write the one-sentence situating prefix now."
        )
        try:
            prefix = await llm.complete(
                system=_SYSTEM,
                user=user,
                model=settings.llm_model_cheap,
                max_tokens=settings.contextual_annotation_max_tokens,
            )
        except Exception as exc:
            # Annotation is an enhancement, not a hard requirement; degrade gracefully.
            logger.warning(
                "contextual annotation failed; proceeding without prefix",
                extra=log_extra(title=title, error=str(exc)),
            )
            prefix = ""

        chunk.contextual_prefix = prefix or None
        if prefix:
            await set_cached_annotation(chunk.content_hash, prefix)

    logger.info(
        "chunk annotation complete",
        extra=log_extra(title=title, chunks=len(chunks), cache_hits=cache_hits),
    )
    return chunks
