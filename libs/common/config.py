"""App configuration loaded from environment variables (12-factor)."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

Environment = Literal["dev", "test", "prod"]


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

    # postgres, sync psycopg driver
    database_url: str = "postgresql+psycopg://taskweave:taskweave@localhost:5432/taskweave"
    db_pool_size: int = Field(default=5, ge=1)
    db_max_overflow: int = Field(default=10, ge=0)

    # redis, ephemeral pub/sub + rate limiting
    redis_url: str = "redis://localhost:6379/0"

    @property
    def is_prod(self) -> bool:
        return self.environment == "prod"


@lru_cache
def get_settings() -> Settings:
    """Process-wide settings singleton."""
    return Settings()
