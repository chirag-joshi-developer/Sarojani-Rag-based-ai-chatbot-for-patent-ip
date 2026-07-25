"""Shared OpenAI client wrapper.

Every LLM and embedding call in Sarojani goes through this module so that
timeouts, retries with backoff, token caps, and usage logging are applied
uniformly. Business logic must never call the OpenAI SDK directly.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, TypeVar

from openai import (
    APIConnectionError,
    APITimeoutError,
    AsyncOpenAI,
    InternalServerError,
    RateLimitError,
)
from pydantic import BaseModel
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential_jitter,
)

from config.settings import get_settings
from observability.langsmith_setup import configure_langsmith_tracing
from observability.logging import get_logger, log_extra

logger = get_logger(__name__)

# Exceptions worth retrying (transient).
_RETRYABLE = (APITimeoutError, APIConnectionError, RateLimitError, InternalServerError)

TModel = TypeVar("TModel", bound=BaseModel)


@dataclass
class UsageTotals:
    """Accumulates token usage/cost across a run (e.g. one ingestion job)."""

    prompt_tokens: int = 0
    completion_tokens: int = 0
    embedding_tokens: int = 0
    requests: int = 0

    def add_chat(self, prompt: int, completion: int) -> None:
        self.prompt_tokens += prompt
        self.completion_tokens += completion
        self.requests += 1

    def add_embedding(self, tokens: int) -> None:
        self.embedding_tokens += tokens
        self.requests += 1

    def as_dict(self) -> dict[str, int]:
        return {
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "embedding_tokens": self.embedding_tokens,
            "requests": self.requests,
        }


class LLMClient:
    """Async wrapper around the OpenAI SDK with retry, timeout, and logging."""

    def __init__(self) -> None:
        settings = get_settings()
        if not settings.openai_api_key:
            raise RuntimeError(
                "OPENAI_API_KEY is not set. Add it to .env before running ingestion "
                "or query phases."
            )
        self._settings = settings
        configure_langsmith_tracing()
        raw_client = AsyncOpenAI(
            api_key=settings.openai_api_key,
            timeout=settings.llm_timeout_seconds,
            max_retries=0,  # we manage retries via tenacity
        )
        if settings.langchain_tracing_v2 and settings.langchain_api_key:
            try:
                from langsmith import wrappers

                self._client = wrappers.wrap_openai(raw_client)
            except Exception as exc:
                logger.warning("LangSmith OpenAI wrap failed; using plain client: %s", exc)
                self._client = raw_client
        else:
            self._client = raw_client
        self.usage = UsageTotals()

    # ── Embeddings ──────────────────────────────────────────────────────
    async def embed(self, texts: list[str]) -> list[list[float]]:
        """Embed a batch of texts with the configured embedding model."""
        if not texts:
            return []

        @retry(
            retry=retry_if_exception_type(_RETRYABLE),
            stop=stop_after_attempt(self._settings.llm_max_retries),
            wait=wait_exponential_jitter(initial=1, max=20),
            reraise=True,
        )
        async def _call() -> Any:
            return await self._client.embeddings.create(
                model=self._settings.embedding_model,
                input=texts,
            )

        resp = await _call()
        if resp.usage is not None:
            self.usage.add_embedding(resp.usage.total_tokens)
        logger.debug(
            "embedding batch complete",
            extra=log_extra(count=len(texts), model=self._settings.embedding_model),
        )
        # Preserve input order.
        return [item.embedding for item in sorted(resp.data, key=lambda d: d.index)]

    async def embed_one(self, text: str) -> list[float]:
        result = await self.embed([text])
        return result[0]

    # ── Chat completion (free text) ─────────────────────────────────────
    async def complete(
        self,
        *,
        system: str,
        user: str,
        model: str | None = None,
        max_tokens: int | None = None,
        temperature: float = 0.0,
    ) -> str:
        """Plain text completion. Always sends an explicit max_tokens cap."""
        model = model or self._settings.llm_model_cheap
        max_tokens = max_tokens or self._settings.llm_max_output_tokens

        @retry(
            retry=retry_if_exception_type(_RETRYABLE),
            stop=stop_after_attempt(self._settings.llm_max_retries),
            wait=wait_exponential_jitter(initial=1, max=20),
            reraise=True,
        )
        async def _call() -> Any:
            return await self._client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                max_tokens=max_tokens,
                temperature=temperature,
            )

        resp = await _call()
        if resp.usage is not None:
            self.usage.add_chat(resp.usage.prompt_tokens, resp.usage.completion_tokens)
        return (resp.choices[0].message.content or "").strip()

    # ── Chat completion (structured output) ─────────────────────────────
    async def complete_structured(
        self,
        *,
        system: str,
        user: str,
        response_model: type[TModel],
        model: str | None = None,
        max_tokens: int | None = None,
        temperature: float = 0.0,
    ) -> TModel:
        """Structured completion enforced via OpenAI response_format parsing."""
        model = model or self._settings.llm_model_synthesis
        max_tokens = max_tokens or self._settings.llm_max_output_tokens

        @retry(
            retry=retry_if_exception_type(_RETRYABLE),
            stop=stop_after_attempt(self._settings.llm_max_retries),
            wait=wait_exponential_jitter(initial=1, max=20),
            reraise=True,
        )
        async def _call() -> Any:
            return await self._client.beta.chat.completions.parse(
                model=model,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                response_format=response_model,
                max_tokens=max_tokens,
                temperature=temperature,
            )

        resp = await _call()
        if resp.usage is not None:
            self.usage.add_chat(resp.usage.prompt_tokens, resp.usage.completion_tokens)
        parsed = resp.choices[0].message.parsed
        if parsed is None:
            raise ValueError("Structured output parsing returned no content")
        return parsed

    async def aclose(self) -> None:
        await self._client.close()


_client: LLMClient | None = None


def get_llm_client() -> LLMClient:
    """Return a lazily-instantiated process-wide client."""
    global _client
    configure_langsmith_tracing()
    if _client is None:
        _client = LLMClient()
    return _client


def reset_llm_client() -> None:
    """Drop cached client (tests / after tracing env changes)."""
    global _client
    _client = None
