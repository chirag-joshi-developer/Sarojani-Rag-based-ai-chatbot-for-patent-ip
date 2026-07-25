"""Tests for content hashing (idempotency key)."""

from ingestion.hashing import content_hash


def test_hash_is_stable() -> None:
    assert content_hash("Section 3(k)") == content_hash("Section 3(k)")


def test_hash_normalizes_whitespace() -> None:
    assert content_hash("a  b\n c") == content_hash("a b c")


def test_hash_differs_on_content() -> None:
    assert content_hash("foo") != content_hash("bar")


def test_hash_is_sha256_hex() -> None:
    h = content_hash("anything")
    assert len(h) == 64
    int(h, 16)  # valid hex
