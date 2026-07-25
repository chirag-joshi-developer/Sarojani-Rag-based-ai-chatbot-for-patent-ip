"""FastAPI application factory."""

from contextlib import asynccontextmanager
from collections.abc import AsyncIterator
import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api.routes import analyze_document, health, metrics, query, ui
from api.middleware.rate_limit import RateLimitMiddleware
from api.middleware.request_id import RequestIdMiddleware
from config.settings import get_settings
from observability.langsmith_setup import configure_langsmith_tracing
from observability.logging import setup_logging
from retrieval.reranker import warmup_reranker


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    setup_logging()
    configure_langsmith_tracing()
    from generation.llm_client import reset_llm_client

    reset_llm_client()
    settings = get_settings()
    if settings.langchain_tracing_v2:
        if settings.langchain_api_key:
            os.environ["LANGCHAIN_API_KEY"] = settings.langchain_api_key
            os.environ["LANGSMITH_API_KEY"] = settings.langchain_api_key
        os.environ["LANGCHAIN_PROJECT"] = settings.langchain_project
        os.environ["LANGSMITH_PROJECT"] = settings.langchain_project
    if settings.reranker_provider == "local":
        warmup_reranker()
    yield


def create_app() -> FastAPI:
    configure_langsmith_tracing()
    settings = get_settings()
    app = FastAPI(
        title="Sarojani — Indian IP Law RAG",
        description=(
            "Retrieval-augmented Q&A over Indian IP and patent law with citations. "
            "Use POST /query; see /docs for schemas."
        ),
        version="0.2.0",
        lifespan=lifespan,
    )
    app.add_middleware(RateLimitMiddleware)
    app.add_middleware(RequestIdMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"] if settings.app_env == "development" else [],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(health.router)
    app.include_router(metrics.router)
    app.include_router(query.router)
    app.include_router(analyze_document.router)
    app.include_router(ui.router)
    return app
