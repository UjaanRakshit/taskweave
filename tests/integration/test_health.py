"""Health and readiness endpoint tests."""

from __future__ import annotations

import api.routes.health as health
import pytest
from fastapi.testclient import TestClient


def test_healthz_ok(client: TestClient) -> None:
    resp = client.get("/healthz")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_readyz_reports_db_redis(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(health, "check_db_connection", lambda: True)
    monkeypatch.setattr(health, "check_redis_connection", lambda: True)
    resp = client.get("/readyz")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ready"
    assert body["checks"] == {"database": True, "redis": True}


def test_readyz_not_ready_when_db_down(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(health, "check_db_connection", lambda: False)
    monkeypatch.setattr(health, "check_redis_connection", lambda: True)
    resp = client.get("/readyz")
    assert resp.status_code == 503
    body = resp.json()
    assert body["status"] == "not_ready"
    assert body["checks"]["database"] is False
    assert body["checks"]["redis"] is True
