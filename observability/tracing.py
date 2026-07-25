"""Lightweight tracing hooks (LangSmith when env configured)."""

from __future__ import annotations

import functools
import time
from collections.abc import Callable
from typing import Any, TypeVar

from observability.logging import get_logger
from observability.metrics import metrics

logger = get_logger(__name__)

F = TypeVar("F", bound=Callable[..., Any])


def traced(stage: str) -> Callable[[F], F]:
    """Decorator: log stage duration and record metrics."""

    def decorator(fn: F) -> F:
        @functools.wraps(fn)
        async def wrapper(*args: Any, **kwargs: Any) -> Any:
            start = time.perf_counter()
            try:
                return await fn(*args, **kwargs)
            finally:
                metrics.record_latency(stage, start)
                logger.debug("stage complete", extra={"stage": stage})

        return wrapper  # type: ignore[return-value]

    return decorator
