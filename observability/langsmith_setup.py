"""Configure LangSmith env vars before any traced OpenAI calls."""

from __future__ import annotations

import os

from config.settings import get_settings
from observability.logging import get_logger

logger = get_logger(__name__)


def configure_langsmith_tracing() -> bool:
    """Mirror .env tracing flags into os.environ for LangSmith / LangChain SDK."""
    settings = get_settings()
    if not settings.langchain_tracing_v2:
        return False
    if not settings.langchain_api_key:
        logger.warning(
            "LANGCHAIN_TRACING_V2 is true but LANGCHAIN_API_KEY is empty; "
            "traces will not appear in LangSmith"
        )
        return False

    os.environ["LANGCHAIN_TRACING_V2"] = "true"
    os.environ["LANGSMITH_TRACING"] = "true"
    os.environ["LANGCHAIN_API_KEY"] = settings.langchain_api_key
    os.environ["LANGSMITH_API_KEY"] = settings.langchain_api_key
    os.environ["LANGCHAIN_PROJECT"] = settings.langchain_project
    os.environ["LANGSMITH_PROJECT"] = settings.langchain_project
    if settings.langsmith_endpoint.strip():
        os.environ["LANGSMITH_ENDPOINT"] = settings.langsmith_endpoint.strip()
    logger.info(
        "LangSmith tracing enabled",
        extra={"project": settings.langchain_project},
    )
    return True
