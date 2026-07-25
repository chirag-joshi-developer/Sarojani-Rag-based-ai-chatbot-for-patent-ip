"""Input sanitization."""

from __future__ import annotations

import re

from config.settings import get_settings

_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


class SanitizationError(ValueError):
    pass


def sanitize_input(text: str) -> str:
    settings = get_settings()
    if not isinstance(text, str):
        raise SanitizationError("query must be text")
    cleaned = _CONTROL_CHARS.sub("", text).strip()
    if not cleaned:
        raise SanitizationError("query is empty after sanitization")
    if len(cleaned) > settings.max_input_length_chars:
        raise SanitizationError(
            f"query exceeds max length ({settings.max_input_length_chars} characters)"
        )
    return cleaned
