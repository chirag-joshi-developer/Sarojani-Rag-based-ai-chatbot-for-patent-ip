"""Final output filtering before API response."""

from __future__ import annotations

import re

from generation.disclaimer import LEGAL_DISCLAIMER

_OVERCERTAINTY = re.compile(
    r"\b(definitely|certainly|guaranteed|always wins|will succeed)\b",
    re.IGNORECASE,
)


def ensure_disclaimer(answer: str) -> str:
    if LEGAL_DISCLAIMER in answer:
        return answer
    return f"{answer.rstrip()}\n\n{LEGAL_DISCLAIMER}"


def filter_output(answer: str) -> str:
    """Append disclaimer; soften extreme certainty phrases (heuristic)."""
    text = _OVERCERTAINTY.sub("may", answer)
    return ensure_disclaimer(text)
