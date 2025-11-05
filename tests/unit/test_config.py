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


def test_bare_database_url_normalized(monkeypatch: pytest.MonkeyPatch) -> None:
    # Fly/Heroku hand out a postgres:// url under a bare DATABASE_URL name
    monkeypatch.delenv("TASKWEAVE_DATABASE_URL", raising=False)
    monkeypatch.setenv("DATABASE_URL", "postgres://u:p@host:5432/db?sslmode=disable")
    s = Settings()
    assert s.database_url == "postgresql+psycopg://u:p@host:5432/db?sslmode=disable"


def test_taskweave_url_takes_precedence(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TASKWEAVE_DATABASE_URL", "postgresql+psycopg://a:b@h:5432/x")
    monkeypatch.setenv("DATABASE_URL", "postgres://u:p@host:5432/db")
    assert Settings().database_url == "postgresql+psycopg://a:b@h:5432/x"


def test_bare_redis_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("TASKWEAVE_REDIS_URL", raising=False)
    monkeypatch.setenv("REDIS_URL", "redis://cache:6379/2")
    assert Settings().redis_url == "redis://cache:6379/2"
