"""Out-of-domain gate via query vs domain-centroid cosine similarity."""

from __future__ import annotations

import json
import math
from pathlib import Path

from config.settings import get_settings
from generation.llm_client import LLMClient
from observability.logging import get_logger, log_extra
from retrieval.ip_query import expand_ip_law_query, signals_ip_law
from retrieval.schemas import DomainGateResult

logger = get_logger(__name__)

DEFAULT_CENTROID_PATH = "./data/domain_centroid.json"


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    if len(a) != len(b) or not a:
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)


def load_domain_centroid(path: str | None = None) -> list[float] | None:
    p = Path(path or DEFAULT_CENTROID_PATH)
    if not p.is_file():
        return None
    data = json.loads(p.read_text(encoding="utf-8"))
    vec = data.get("centroid")
    if not isinstance(vec, list) or not vec:
        return None
    return [float(x) for x in vec]


async def check_domain(
    query: str,
    llm: LLMClient,
    *,
    centroid_path: str | None = None,
) -> DomainGateResult:
    """Return in_domain=False when similarity to centroid is below threshold."""
    settings = get_settings()
    threshold = settings.domain_gate_similarity_threshold
    centroid = load_domain_centroid(centroid_path)
    if centroid is None:
        logger.warning(
            "domain centroid file missing; gate passes all queries",
            extra=log_extra(path=centroid_path or DEFAULT_CENTROID_PATH),
        )
        return DomainGateResult(
            in_domain=True,
            similarity=1.0,
            threshold=threshold,
            message="centroid not configured; gate skipped",
        )

    q_raw = query.strip()
    q_embed = expand_ip_law_query(q_raw)
    q_emb = await llm.embed_one(q_embed)
    sim = _cosine_similarity(q_emb, centroid)
    lexicon_hit = signals_ip_law(q_raw) or signals_ip_law(q_embed)
    in_domain = sim >= threshold or lexicon_hit
    return DomainGateResult(
        in_domain=in_domain,
        similarity=sim,
        threshold=threshold,
        message=None if in_domain else "query appears outside Indian IP law corpus",
    )
