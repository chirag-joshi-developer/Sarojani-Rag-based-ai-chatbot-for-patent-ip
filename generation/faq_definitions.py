"""Surface-level answers for common IP vocabulary questions (no corpus required)."""

from __future__ import annotations

import re

_FAQ: tuple[tuple[re.Pattern[str], str], ...] = (
    (
        re.compile(
            r"^what\s+is\s+ip(\s+law|\s+rights?)?\??$|^define\s+ip\??$|^meaning\s+of\s+ip\??$",
            re.IGNORECASE,
        ),
        (
            "Intellectual property (IP) means legal rights over creations of the mind — "
            "such as inventions, brands, designs, and creative works. "
            "In India, the main forms are patents (inventions), copyrights (literary and "
            "artistic works), trademarks (brand names and logos), designs, and geographical "
            "indications, each governed by its own statute and rules."
        ),
    ),
    (
        re.compile(
            r"^what\s+is\s+intellectual\s+property(\s+rights?|\s+law)?\??$|^define\s+intellectual\s+property\??$",
            re.IGNORECASE,
        ),
        (
            "Intellectual property is the collective name for legal rights that protect "
            "intangible creations and commercial goodwill — for example inventions, books "
            "and music, product designs, and distinctive brand signs. "
            "Indian law addresses these mainly through the Patents Act, Copyright Act, "
            "Trade Marks Act, Designs Act, and related IP statutes."
        ),
    ),
    (
        re.compile(
            r"^what\s+is\s+(a\s+)?trademark\??$|^what\s+is\s+(a\s+)?trade\s+mark\??$|^define\s+trademark\??$",
            re.IGNORECASE,
        ),
        (
            "A trademark is a sign — such as a word, logo, label, or combination — that "
            "identifies goods or services of one undertaking and distinguishes them from others. "
            "Registration and protection in India are principally under the Trade Marks Act, 1999."
        ),
    ),
    (
        re.compile(
            r"^what\s+is\s+(a\s+)?patent\??$|^define\s+patent\??$",
            re.IGNORECASE,
        ),
        (
            "A patent is an exclusive right granted for an invention that is new, involves an "
            "inventive step, and is capable of industrial application. "
            "In India, patents are governed by the Patents Act, 1970 (as amended), "
            "administered through the Indian Patent Office."
        ),
    ),
    (
        re.compile(
            r"^what\s+is\s+copyright\??$|^define\s+copyright\??$",
            re.IGNORECASE,
        ),
        (
            "Copyright protects original literary, artistic, musical, and certain other works, "
            "giving the author exclusive rights to use and license the work for a statutory period. "
            "In India, copyright is governed by the Copyright Act, 1957."
        ),
    ),
)


def _normalize(question: str) -> str:
    q = re.sub(r"\s+", " ", question.strip())
    return q.rstrip("?")


def get_faq_definition(question: str) -> str | None:
    """Return a short definitional answer for known FAQ phrasing, else None."""
    q = _normalize(question)
    if not q:
        return None
    for pattern, answer in _FAQ:
        if pattern.search(q):
            return answer
    return None
