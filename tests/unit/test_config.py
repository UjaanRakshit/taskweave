"""Settings tests."""

from __future__ import annotations

import pytest
from common.config import Settings


def test_defaults() -> None:
    s = Settings()
    assert s.environment == "dev"
    assert s.debug is False
    assert s.database_url.startswith("postgresql+psycopg://")
    assert s.redis_url.startswith("redis://")
    assert s.is_prod is False


def test_env_override(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TASKWEAVE_ENVIRONMENT", "prod")
    monkeypatch.setenv("TASKWEAVE_DB_POOL_SIZE", "12")
    s = Settings()
    assert s.environment == "prod"
    assert s.is_prod is True
    assert s.db_pool_size == 12


def test_invalid_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TASKWEAVE_ENVIRONMENT", "staging")
    with pytest.raises(ValueError):
        Settings()
