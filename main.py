"""Sarojani FastAPI entrypoint."""

from observability.langsmith_setup import configure_langsmith_tracing

configure_langsmith_tracing()

from api.app import create_app

app = create_app()
