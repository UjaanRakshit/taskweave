"""Rate limiting: 429 + Retry-After in the envelope, and fail-open on Redis down."""

from __future__ import annotations

import pytest
from common.config import get_settings
from common.redis_client import get_redis
from fastapi import FastAPI
from fastapi.testclient import TestClient


def _client(app: FastAPI, email: str = "rl@example.com") -> TestClient:
    c = TestClient(app, raise_server_exceptions=False)
    c.post("/api/v1/auth/signup", json={"email": email, "password": "supersecret123"})
    c.post("/api/v1/auth/login", json={"email": email, "password": "supersecret123"})
    return c


@pytest.fixture
def _flush_redis() -> None:
    try:
        get_redis().flushdb()
    except Exception:
        pytest.skip("redis not available")


def test_rate_limit_429_with_retry_after(
    app: FastAPI, clean_db: None, _flush_redis: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    # tighten the per-tenant limit so a handful of requests trips it
    settings = get_settings()
    monkeypatch.setattr(settings, "rate_limit_per_tenant", 3)
    monkeypatch.setattr(settings, "rate_limit_per_api_key", 3)

    c = _client(app)
    statuses = [c.get("/api/v1/workflows").status_code for _ in range(8)]
    assert 429 in statuses

    last = c.get("/api/v1/workflows")
    if last.status_code == 429:
        assert last.json()["error"]["code"] == "rate_limited"
        assert "Retry-After" in last.headers


def test_rate_limit_fails_open_on_redis_down(
    app: FastAPI, clean_db: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    # a limiter that always raises stands in for Redis being unreachable
    import common.ratelimit as rl

    def _boom(*args: object, **kwargs: object) -> object:
        raise ConnectionError("redis down")

    monkeypatch.setattr(rl, "get_redis", _boom)
    settings = get_settings()
    monkeypatch.setattr(settings, "rate_limit_per_tenant", 1)

    c = _client(app)
    # with the limiter failing open, every request still succeeds
    statuses = [c.get("/api/v1/workflows").status_code for _ in range(5)]
    assert all(s == 200 for s in statuses)
