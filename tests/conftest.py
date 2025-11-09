"""Shared test fixtures."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
import structlog
from common.config import get_settings
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.engine import Engine


@pytest.fixture(autouse=True)
def reset_structlog() -> Iterator[None]:
    # structlog config and contextvars are process global, so wipe them around
    # every test to keep the logging-capture tests from leaking into each other
    structlog.reset_defaults()
    structlog.contextvars.clear_contextvars()
    yield
    structlog.reset_defaults()
    structlog.contextvars.clear_contextvars()


@pytest.fixture
def app() -> FastAPI:
    get_settings.cache_clear()
    from api.main import create_app

    return create_app()


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c


@pytest.fixture(scope="session")
def db_engine() -> Engine:
    # importing models registers every table on the shared metadata
    import db.models  # noqa: F401
    from db.base import Base
    from db.session import get_engine

    engine = get_engine()
    Base.metadata.create_all(engine)
    return engine


@pytest.fixture
def clean_db(db_engine: Engine) -> Iterator[None]:
    # truncate every mapped table dynamically so adding a model never breaks this
    import db.models  # noqa: F401
    from db.base import Base

    names = ", ".join(t.name for t in Base.metadata.sorted_tables)
    if names:
        with db_engine.begin() as conn:
            conn.execute(text(f"TRUNCATE {names} RESTART IDENTITY CASCADE"))
    yield
