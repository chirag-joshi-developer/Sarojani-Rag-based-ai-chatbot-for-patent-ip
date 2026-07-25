"""Structure-aware pre-splitting of legal documents.

Runs before semantic chunking. Splits raw document text on legal structural
boundaries so that each downstream chunk stays within a single logical unit
(a section of an Act, or a labelled block of a judgment). Heuristic and
regex-based; when no structure is detected the whole text is returned as one
unit and the semantic chunker handles it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass
class StructuralUnit:
    """A logical block of a legal document with an optional reference label."""

    text: str
    section_reference: str | None = None


# ── Acts / Rules ────────────────────────────────────────────────────────
# Matches lines beginning a section, e.g. "3. Definitions", "Section 3(k)",
# "3A. ...", including sub-section and clause markers used in Indian statutes.
_SECTION_RE = re.compile(
    r"^\s*(?:Section\s+)?(\d+[A-Z]?)\.?\s*(?:\(([0-9a-zA-Z]+)\))?\s",
    re.MULTILINE,
)

# ── Judgments ───────────────────────────────────────────────────────────
# Labelled blocks and numbered paragraphs common in Indian judgments.
_JUDGMENT_MARKERS = [
    r"HELD\s*:?",
    r"ORDER",
    r"JUDGMENT",
    r"JUDGEMENT",
    r"FACTS\s*:?",
    r"ANALYSIS\s*:?",
    r"REASONING\s*:?",
    r"CONCLUSION\s*:?",
    r"Proviso\s*:?",
    r"Explanation\s*\.?\s*",
]
_JUDGMENT_RE = re.compile(
    r"^\s*(" + "|".join(_JUDGMENT_MARKERS) + r")",
    re.MULTILINE | re.IGNORECASE,
)
# Numbered paragraphs like "12." or "12)" at line start (judgment paras).
_PARA_RE = re.compile(r"^\s*(\d{1,3})[\.\)]\s+", re.MULTILINE)


def _split_on_pattern(
    text: str, pattern: re.Pattern[str], label_from_match
) -> list[StructuralUnit]:
    """Split text at each match start, labelling each unit from its match."""
    matches = list(pattern.finditer(text))
    if not matches:
        return []

    units: list[StructuralUnit] = []
    # Preamble before the first match, if substantial.
    preamble = text[: matches[0].start()].strip()
    if preamble:
        units.append(StructuralUnit(text=preamble, section_reference=None))

    for i, m in enumerate(matches):
        start = m.start()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        block = text[start:end].strip()
        if not block:
            continue
        units.append(StructuralUnit(text=block, section_reference=label_from_match(m)))
    return units


def _section_label(m: re.Match[str]) -> str:
    section = m.group(1)
    sub = m.group(2)
    return f"Section {section}({sub})" if sub else f"Section {section}"


def split_structure(text: str, doc_type: str | None = None) -> list[StructuralUnit]:
    """Split document text into structural units.

    doc_type is a hint ("act", "rule", "policy", "judgment"); when unknown we
    try statute-style section splitting first, then judgment markers.
    """
    text = text.strip()
    if not text:
        return []

    is_judgment = doc_type == "judgment"

    if not is_judgment:
        section_units = _split_on_pattern(text, _SECTION_RE, _section_label)
        # Require a few sections before trusting statute structure.
        if len(section_units) >= 3:
            return section_units

    # Judgment-style: split on labelled blocks, else numbered paragraphs.
    marker_units = _split_on_pattern(
        text, _JUDGMENT_RE, lambda m: m.group(1).strip().rstrip(":").title()
    )
    if len(marker_units) >= 2:
        return marker_units

    para_units = _split_on_pattern(text, _PARA_RE, lambda m: f"Para {m.group(1)}")
    if len(para_units) >= 4:
        return para_units

    # No reliable structure detected: one unit, semantic chunker handles it.
    return [StructuralUnit(text=text, section_reference=None)]
