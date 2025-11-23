"""App configuration loaded from environment variables (12-factor)."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import AliasChoices, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

Environment = Literal["dev", "test", "prod"]


def _normalize_pg_url(url: str) -> str:
    """Force the psycopg driver on a Postgres URL.

    Managed providers (Fly, Heroku, etc.) hand out `postgres://...` or
    `postgresql://...`; SQLAlchemy needs the explicit `postgresql+psycopg://`
    driver, so rewrite the scheme while leaving everything else untouched.
    """
    if url.startswith("postgresql+"):
        return url
    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url[len("postgresql://") :]
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url[len("postgres://") :]
    return url


class Settings(BaseSettings):
    """All runtime config. Values come from env vars or a local .env file."""

    model_config = SettingsConfigDict(
        env_prefix="TASKWEAVE_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    environment: Environment = "dev"
    debug: bool = False
    log_level: str = "INFO"

    # postgres, sync psycopg driver. Reads TASKWEAVE_DATABASE_URL first, then a
    # bare DATABASE_URL (what Fly/Heroku set on attach).
    database_url: str = Field(
        default="postgresql+psycopg://taskweave:taskweave@localhost:5432/taskweave",
        validation_alias=AliasChoices("TASKWEAVE_DATABASE_URL", "DATABASE_URL"),
    )
    db_pool_size: int = Field(default=5, ge=1)
    db_max_overflow: int = Field(default=10, ge=0)

    # redis, ephemeral pub/sub + rate limiting. Reads TASKWEAVE_REDIS_URL first,
    # then a bare REDIS_URL.
    redis_url: str = Field(
        default="redis://localhost:6379/0",
        validation_alias=AliasChoices("TASKWEAVE_REDIS_URL", "REDIS_URL"),
    )

    # auth / sessions
    session_cookie_name: str = "tw_session"
    session_ttl_seconds: int = Field(default=60 * 60 * 24 * 7, gt=0)

    # execution durability
    reaper_interval_seconds: float = Field(default=5.0, gt=0)
    worker_heartbeat_seconds: float = Field(default=10.0, gt=0)

    # rate limiting (fixed-window token bucket over Redis; fails open)
    rate_limit_enabled: bool = True
    rate_limit_window_seconds: int = Field(default=60, gt=0)
    rate_limit_per_api_key: int = Field(default=600, gt=0)
    rate_limit_per_tenant: int = Field(default=1200, gt=0)

    @field_validator("database_url", mode="after")
    @classmethod
    def _force_psycopg(cls, value: str) -> str:
        return _normalize_pg_url(value)

    @property
    def is_prod(self) -> bool:
        return self.environment == "prod"


@lru_cache
def get_settings() -> Settings:
    """Process-wide settings singleton."""
    return Settings()
