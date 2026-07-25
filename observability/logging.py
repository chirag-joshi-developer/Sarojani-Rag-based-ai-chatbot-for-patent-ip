"""Structured JSON logging."""

import logging
import sys
from typing import Any

from pythonjsonlogger import jsonlogger

from config.settings import get_settings

# Keys that must not appear in logging `extra=` (they overwrite LogRecord fields).
_LOG_RECORD_ATTRS = frozenset(
    logging.LogRecord("", 0, "", 0, "", (), None).__dict__.keys()
)

# Friendlier names for common structured fields that clash with LogRecord.
_KEY_ALIASES = {"filename": "source_filename"}


def setup_logging() -> None:
    settings = get_settings()
    root = logging.getLogger()
    root.handlers.clear()
    root.setLevel(settings.log_level.upper())

    handler = logging.StreamHandler(sys.stdout)
    formatter = jsonlogger.JsonFormatter(
        "%(asctime)s %(name)s %(levelname)s %(message)s",
        rename_fields={"asctime": "timestamp", "levelname": "level"},
    )
    handler.setFormatter(formatter)
    root.addHandler(handler)


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)


def log_extra(**kwargs: Any) -> dict[str, Any]:
    """Attach structured fields to a log record via `extra=`.

    Renames keys that collide with standard LogRecord attributes (e.g. ``filename``
    -> ``source_filename``) so structured logging never raises KeyError.
    """
    out: dict[str, Any] = {}
    for key, value in kwargs.items():
        safe_key = _KEY_ALIASES.get(key, key)
        if safe_key in _LOG_RECORD_ATTRS:
            safe_key = f"ctx_{safe_key}"
        out[safe_key] = value
    return out
