"""Tests for FAQ definitional answers."""

from generation.faq_definitions import get_faq_definition


def test_what_is_ip() -> None:
    ans = get_faq_definition("what is ip")
    assert ans is not None
    assert "intellectual property" in ans.lower()
    assert "patent" in ans.lower()


def test_trademark() -> None:
    ans = get_faq_definition("What is a trademark?")
    assert ans is not None
    assert "Trade Marks Act" in ans


def test_unrelated_none() -> None:
    assert get_faq_definition("what is the weather") is None
