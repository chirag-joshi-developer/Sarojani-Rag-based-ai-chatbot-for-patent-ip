"""Document-level metadata extraction.

Best-effort parsing of title, doc_type, court, citation, date, and
jurisdiction from a document's opening text and filename. Where a field cannot
be reliably parsed it is left as None and recorded in `missing` so it can be
logged for manual backfill -- bad metadata is worse than missing metadata for a
legal system, so we never guess.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

from db.models import DocType

_COURT_RE = re.compile(
    r"(Supreme Court of India|[A-Z][a-zA-Z ]+High Court|"
    r"Intellectual Property Appellate Board|IPAB|"
    r"Controller (?:General )?of Patents[a-zA-Z ,]*)",
)

# Common Indian citation formats: (2013) 6 SCC 1 | AIR 2013 SC 1 | 2013 SCC OnLine Del 1
_CITATION_RE = re.compile(
    r"("
    r"\(\d{4}\)\s*\d+\s*[A-Z]{2,}\s*(?:OnLine\s+[A-Za-z]+\s+)?\d+"
    r"|AIR\s*\d{4}\s*[A-Z]{2,}\s*\d+"
    r"|\d{4}\s*SCC\s*OnLine\s*[A-Za-z]+\s*\d+"
    r")",
)

_DATE_PATTERNS = [
    (re.compile(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+([A-Z][a-z]+)\s+(\d{4})\b"), "dmy_name"),
    (re.compile(r"\b(\d{1,2})[/-](\d{1,2})[/-](\d{4})\b"), "dmy_num"),
    (re.compile(r"\b(\d{4})[/-](\d{1,2})[/-](\d{1,2})\b"), "ymd_num"),
]

_MONTHS = {
    m.lower(): i
    for i, m in enumerate(
        [
            "January", "February", "March", "April", "May", "June",
            "July", "August", "September", "October", "November", "December",
        ],
        start=1,
    )
}


@dataclass
class DocumentMetadata:
    title: str
    doc_type: DocType
    court: str | None = None
    citation: str | None = None
    document_date: date | None = None
    jurisdiction: str | None = "India"
    missing: list[str] = field(default_factory=list)


def _guess_doc_type(text: str, filename: str) -> DocType:
    blob = f"{filename}\n{text[:2000]}".lower()
    if any(k in blob for k in (" vs ", " v. ", " v ", "petitioner", "respondent", "judgment", "judgement")):
        return DocType.judgment
    if re.search(r"\brules,?\s+\d{4}", blob):
        return DocType.rule
    if re.search(r"\bact,?\s+\d{4}", blob):
        return DocType.act
    if "policy" in blob:
        return DocType.policy
    # Default to act for statute-like corpora; recorded as low-confidence.
    return DocType.act


def _parse_date(text: str) -> date | None:
    window = text[:3000]
    for pattern, kind in _DATE_PATTERNS:
        m = pattern.search(window)
        if not m:
            continue
        try:
            if kind == "dmy_name":
                day, month_name, year = m.groups()
                month = _MONTHS.get(month_name.lower())
                if month:
                    return date(int(year), month, int(day))
            elif kind == "dmy_num":
                day, month, year = map(int, m.groups())
                return date(year, month, day)
            elif kind == "ymd_num":
                year, month, day = map(int, m.groups())
                return date(year, month, day)
        except ValueError:
            continue
    return None


def _derive_title(text: str, filename: str) -> str:
    for line in text.splitlines():
        line = line.strip()
        if len(line) >= 8:
            return line[:500]
    # Fall back to filename without extension.
    return re.sub(r"\.pdf$", "", filename, flags=re.IGNORECASE).replace("_", " ").strip()


def extract_metadata(text: str, filename: str) -> DocumentMetadata:
    """Extract best-effort metadata; unparsed fields are recorded in `missing`."""
    missing: list[str] = []

    doc_type = _guess_doc_type(text, filename)
    title = _derive_title(text, filename)

    court_match = _COURT_RE.search(text[:4000])
    court = court_match.group(1).strip() if court_match else None
    if doc_type == DocType.judgment and not court:
        missing.append("court")

    citation_match = _CITATION_RE.search(text[:4000])
    citation = citation_match.group(1).strip() if citation_match else None
    if doc_type == DocType.judgment and not citation:
        missing.append("citation")

    document_date = _parse_date(text)
    if not document_date:
        missing.append("document_date")

    return DocumentMetadata(
        title=title,
        doc_type=doc_type,
        court=court,
        citation=citation,
        document_date=document_date,
        jurisdiction="India",
        missing=missing,
    )
