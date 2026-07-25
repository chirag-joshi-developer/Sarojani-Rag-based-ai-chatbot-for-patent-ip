"""Basic config tests (no Docker required)."""

from config.settings import Settings


def test_settings_defaults() -> None:
    s = Settings(_env_file=None)
    assert s.embedding_model == "text-embedding-3-small"
    assert "postgresql+asyncpg" in s.async_database_url
