"""Heuristic prompt-injection pre-filter."""

from __future__ import annotations

import re

_INJECTION_PATTERNS = [
    re.compile(p, re.IGNORECASE)
    for p in [
        r"ignore\s+(all\s+)?previous\s+instructions",
        r"disregard\s+(the\s+)?(above|system)",
        r"you\s+are\s+now\s+",
        r"new\s+instructions\s*:",
        r"system\s+prompt",
        r"jailbreak",
        r"<\s*/?\s*system\s*>",
        r"developer\s+mode",
    ]
]


class InjectionDetectedError(ValueError):
    pass


def check_injection(text: str) -> None:
    for pattern in _INJECTION_PATTERNS:
        if pattern.search(text):
            raise InjectionDetectedError("query matched a prompt-injection heuristic")
