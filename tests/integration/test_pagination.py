"""Cursor pagination across list endpoints."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.testclient import TestClient

_GRAPH = {"nodes": [{"key": "a", "type": "delay", "config": {"delay_ms": 500}}], "edges": []}


def _client(app: FastAPI, email: str = "pg@example.com") -> TestClient:
    c = TestClient(app, raise_server_exceptions=False)
    c.post("/api/v1/auth/signup", json={"email": email, "password": "supersecret123"})
    c.post("/api/v1/auth/login", json={"email": email, "password": "supersecret123"})
    return c


def test_workflows_paginate_with_cursor(app: FastAPI, clean_db: None) -> None:
    c = _client(app)
    for i in range(5):
        c.post("/api/v1/workflows", json={"name": f"wf{i}"})

    first = c.get("/api/v1/workflows?limit=2").json()
    assert len(first["data"]) == 2
    assert first["next_cursor"] is not None

    second = c.get(f"/api/v1/workflows?limit=2&cursor={first['next_cursor']}").json()
    assert len(second["data"]) == 2

    first_ids = {w["id"] for w in first["data"]}
    second_ids = {w["id"] for w in second["data"]}
    assert first_ids.isdisjoint(second_ids)  # no overlap across pages


def test_pagination_walks_all_items_once(app: FastAPI, clean_db: None) -> None:
    c = _client(app)
    for i in range(5):
        c.post("/api/v1/workflows", json={"name": f"wf{i}"})

    seen: list[str] = []
    cursor = None
    for _ in range(10):
        url = "/api/v1/workflows?limit=2" + (f"&cursor={cursor}" if cursor else "")
        page = c.get(url).json()
        seen.extend(w["id"] for w in page["data"])
        cursor = page["next_cursor"]
        if cursor is None:
            break
    assert len(seen) == 5
    assert len(set(seen)) == 5  # every workflow exactly once


def test_runs_paginate_newest_first(app: FastAPI, clean_db: None) -> None:
    c = _client(app)
    wid = c.post("/api/v1/workflows", json={"name": "wf"}).json()["id"]
    c.post(f"/api/v1/workflows/{wid}/versions", json={"graph": _GRAPH})
    made = [c.post(f"/api/v1/workflows/{wid}/runs", json={}).json()["id"] for _ in range(3)]

    page = c.get("/api/v1/runs?limit=2").json()
    assert len(page["data"]) == 2
    # newest run first
    assert page["data"][0]["id"] == made[-1]


def test_invalid_cursor_is_422(app: FastAPI, clean_db: None) -> None:
    c = _client(app)
    resp = c.get("/api/v1/workflows?cursor=not-a-uuid")
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "validation_error"
