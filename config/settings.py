"""Application configuration from environment variables."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, computed_field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Central settings for Sarojani; all secrets and tunables come from .env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: Literal["development", "production"] = "development"
    log_level: str = "INFO"
    api_host: str = "0.0.0.0"
    api_port: int = 8000

    openai_api_key: str = Field(default="", description="Required for embeddings and LLM phases")
    embedding_model: str = "text-embedding-3-small"
    llm_model_cheap: str = "gpt-4o-mini"
    llm_model_synthesis: str = "gpt-4o"
    llm_max_output_tokens: int = 1536
    llm_timeout_seconds: int = 30
    llm_max_retries: int = 3

    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_db: str = "ip_law_rag"
    postgres_user: str = "sarojani"
    postgres_password: str = "change_me_in_production"
    database_url: str = ""

    hnsw_m: int = 24
    hnsw_ef_construction: int = 150
    hnsw_ef_search: int = 128

    redis_host: str = "localhost"
    redis_port: int = 6379
    redis_db: int = 0
    cache_ttl_seconds: int = 86400
    semantic_cache_similarity_threshold: float = 0.95

    retrieval_top_k: int = 20
    rerank_top_n: int = 3
    rrf_lexical_weight: float = 1.55
    retrieval_neighbor_chunks: int = 2
    retrieval_expand_min_score: float = 0.28
    domain_gate_similarity_threshold: float = 0.32

    reranker_provider: Literal["local", "cohere"] = "local"
    cohere_api_key: str = ""

    langchain_tracing_v2: bool = False
    langchain_api_key: str = ""
    langchain_project: str = "sarojani-ip-law-rag"
    langsmith_endpoint: str = Field(
        default="",
        description="Optional: https://api.smith.langchain.com or EU endpoint if your workspace is in EU",
    )

    max_input_length_chars: int = 4000
    rate_limit_requests_per_minute: int = 20
    request_timeout_seconds: int = 120

    upload_max_bytes: int = 2_000_000
    upload_max_chars: int = 12_000
    upload_max_pdf_pages: int = 1

    raw_pdf_dir: str = "./data/raw_pdfs"
    ocr_enabled: bool = True

    # ── Ingestion tunables (Phase 3) ────────────────────
    embedding_dimensions: int = 1536
    embedding_batch_size: int = 128
    # Scanned-page detection: chars of extractable text below which a page
    # that contains image blocks is treated as scanned and routed to OCR.
    scanned_page_min_chars: int = 100
    # OCR quality gate: pages failing these thresholds are quarantined, not embedded.
    ocr_min_mean_confidence: float = 60.0
    ocr_min_alnum_ratio: float = 0.55
    ocr_min_avg_word_len: float = 2.0
    ocr_dpi: int = 300
    # Semantic-first chunker
    chunk_target_chars: int = 1200
    chunk_max_chars: int = 2000
    chunk_min_chars: int = 200
    chunk_overlap_chars: int = 150
    semantic_breakpoint_percentile: float = 90.0
    contextual_annotation_max_tokens: int = 120

    @computed_field  # type: ignore[prop-decorator]
    @property
    def async_database_url(self) -> str:
        if self.database_url:
            return self.database_url
        return (
            f"postgresql+asyncpg://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    @computed_field  # type: ignore[prop-decorator]
    @property
    def redis_url(self) -> str:
        return f"redis://{self.redis_host}:{self.redis_port}/{self.redis_db}"


@lru_cache
def get_settings() -> Settings:
    return Settings()
