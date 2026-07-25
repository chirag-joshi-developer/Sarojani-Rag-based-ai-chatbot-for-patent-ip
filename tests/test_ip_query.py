"""Tests for IP-law query expansion and lexicon."""

from retrieval.ip_query import expand_ip_law_query, signals_ip_law


def test_what_is_ip_signals_law_not_network() -> None:
    assert signals_ip_law("what is ip")
    assert not signals_ip_law("what is my ip address on this router")


def test_expand_ip_to_intellectual_property() -> None:
    out = expand_ip_law_query("what is ip")
    assert "intellectual property" in out.lower()
    assert "address" not in out.lower()


def test_network_ip_not_expanded() -> None:
    q = "configure static ip address for server"
    assert q == expand_ip_law_query(q)
    assert not signals_ip_law(q)


def test_patent_keyword() -> None:
    assert signals_ip_law("Section 3(k) patentability")
