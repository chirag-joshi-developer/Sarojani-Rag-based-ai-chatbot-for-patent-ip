"""PII redaction (Indian identifiers + common patterns)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

# PAN: AAAAA9999A
_PAN = re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b", re.IGNORECASE)
# Aadhaar: 12 digits, optional spaces
_AADHAAR_GROUPED = re.compile(r"\b(?:\d{4}\s?){3}\d{4}\b")
_AADHAAR_CONTEXT = re.compile(
    r"(aadhaar|aadhar|adhar)(\s+card)?(\s+number)?\s*[:\-]?\s*(\d{10,12})\b",
    re.IGNORECASE,
)
_AADHAAR_STANDALONE = re.compile(r"\b\d{12}\b")
_EMAIL = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b")
_PHONE = re.compile(r"\b(?:\+91[\s-]?)?[6-9]\d{9}\b")

_PLACEHOLDER = {
    "PAN": "[PAN]",
    "AADHAAR": "[adhar card number]",
    "EMAIL": "[email]",
    "PHONE": "[phone number]",
}


@dataclass
class RedactionResult:
    text: str
    redacted_types: list[str] = field(default_factory=list)


def _mark(types: list[str], label: str) -> None:
    if label not in types:
        types.append(label)


def redact_pii(text: str) -> RedactionResult:
    types: list[str] = []
    out = text

    def _aadhaar_context_sub(match: re.Match[str]) -> str:
        _mark(types, "AADHAAR")
        prefix = match.group(1)
        middle = match.group(2) or ""
        number_label = match.group(3) or ""
        return f"{prefix}{middle}{number_label} {_PLACEHOLDER['AADHAAR']}".strip()

    out = _AADHAAR_CONTEXT.sub(_aadhaar_context_sub, out)

    for label, pattern in (
        ("PAN", _PAN),
        ("AADHAAR", _AADHAAR_GROUPED),
        ("AADHAAR", _AADHAAR_STANDALONE),
        ("EMAIL", _EMAIL),
    ):
        def _sub(m: re.Match[str], lbl: str = label) -> str:
            _mark(types, lbl)
            return _PLACEHOLDER[lbl]

        out = pattern.sub(_sub, out)

    # Phone last so 10-digit Aadhaar-like numbers after explicit aadhar context are already gone.
    out = _PHONE.sub(lambda _m: (_mark(types, "PHONE"), _PLACEHOLDER["PHONE"])[1], out)

    return RedactionResult(text=out, redacted_types=types)
