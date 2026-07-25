"""Tests for log_extra reserved-key handling."""

import logging

from observability.logging import log_extra


def test_filename_does_not_clash_with_log_record() -> None:
    logger = logging.getLogger("test.log_extra")
    # Must not raise KeyError (filename is a LogRecord attribute).
    logger.warning("test", extra=log_extra(source_filename="doc.pdf"))


def test_filename_alias_via_legacy_key() -> None:
    extra = log_extra(filename="legacy.pdf")
    assert extra["source_filename"] == "legacy.pdf"
    assert "filename" not in extra
