"""Expand ambiguous queries and detect Indian IP-law intent (e.g. IP vs IP address)."""

from __future__ import annotations

import re

# Networking / IT "IP" — do not expand to intellectual property.
_IP_ADDRESS_SIGNALS = re.compile(
    r"\b("
    r"ip\s*address|ip\s*addr|ipv4|ipv6|subnet|dhcp|dns|router|"
    r"network\s+ip|public\s+ip|private\s+ip|static\s+ip|"
    r"mac\s+address|ping|tcp/ip|udp|vlan|firewall|port\s+number"
    r")\b",
    re.IGNORECASE,
)

# Famous / common IP-law vocabulary (Indian + general).
_IP_LAW_PATTERNS: tuple[re.Pattern[str], ...] = tuple(
    re.compile(p, re.IGNORECASE)
    for p in (
        r"\bintellectual property\b",
        r"\bwhat\s+is\s+ip\b",
        r"\bmeaning\s+of\s+ip\b",
        r"\bip\s+rights?\b",
        r"\bip\s+law\b",
        r"\bpatents?\b",
        r"\bpatentability\b",
        r"\bcopyrights?\b",
        r"\btrade\s*marks?\b",
        r"\btrademarks?\b",
        r"\bdesigns?\s+act\b",
        r"\bgeographical indication\b",
        r"\bGI\s+tag\b",
        r"\bPCT\b",
        r"\bParis\s+convention\b",
        r"\bBerne\s+convention\b",
        r"\bIndian\s+Patent\s+Office\b",
        r"\bIPO\b",
        r"\bCGPDTM\b",
        r"\bPatents\s+Act\b",
        r"\bCopyright\s+Act\b",
        r"\bTrade\s*Marks\s+Act\b",
        r"\bSection\s+3\s*\(\s*[a-k]\s*\)",
        r"\bSection\s+3\b",
        r"\b3\s*\(\s*k\s*\)",
        r"\b3\s*\(\s*d\s*\)",
        r"\binfringement\b",
        r"\bcompulsory\s+licen[cs]e\b",
        r"\bprior\s+art\b",
        r"\butility\s+model\b",
        r"\bplant\s+variety\b",
        r"\bsemiconductor\b",
        r"\blayout\s+design\b",
        r"\bOPPI\b",
        r"\bIPAB\b",
        r"\bIPR\b",
        r"\bIPRs\b",
    )
)

# Whole-word "ip" not already intellectual property / networking.
_STANDALONE_IP = re.compile(
    r"\bip\b(?!\s*(address|addr|law|rights?)\b)",
    re.IGNORECASE,
)


def signals_ip_law(query: str) -> bool:
    """True when the question is likely about IP law, not general trivia."""
    text = query.strip()
    if not text:
        return False
    if _IP_ADDRESS_SIGNALS.search(text):
        return False
    return any(p.search(text) for p in _IP_LAW_PATTERNS)


def expand_ip_law_query(query: str) -> str:
    """Rewrite ambiguous tokens so embeddings and retrieval stay in-domain."""
    text = query.strip()
    if not text or _IP_ADDRESS_SIGNALS.search(text):
        return text

    if _STANDALONE_IP.search(text) and not re.search(
        r"\bintellectual\s+property\b", text, re.IGNORECASE
    ):
        text = _STANDALONE_IP.sub("intellectual property", text)

    abbrev_map = (
        (re.compile(r"\bIPRs?\b"), "intellectual property rights"),
        (re.compile(r"\bPCT\b"), "Patent Cooperation Treaty"),
        (re.compile(r"\bGI\b(?=\s+tag|\s+indication|$)"), "geographical indication"),
    )
    for pattern, replacement in abbrev_map:
        text = pattern.sub(replacement, text)

    if signals_ip_law(text) and "Indian" not in text and "India" not in text:
        # Nudge centroid / retrieval toward corpus without changing user-visible question.
        text = f"{text} (Indian intellectual property and patent law)"

    return text
