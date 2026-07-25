"""Request/response schemas for the HTTP API."""

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: str = Field(description="Overall status: ok if all critical deps are up")
    app: str = Field(description="Application name")
    environment: str = Field(description="APP_ENV value")
    postgres: str = Field(description="Postgres + pgvector check")
    redis: str = Field(description="Redis ping result")


class ReadyResponse(BaseModel):
    """Lightweight liveness probe (no dependency checks)."""

    status: str = "alive"
