"""Workflow and version endpoint tests (require a real Postgres)."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.testclient import TestClient

GOOD_GRAPH = {
    "nodes": [
        {"key": "a", "type": "http", "config": {"url": "https://example.com"}},
        {"key": "b", "type": "delay", "config": {"delay_ms": 500}},
    ],
    "edges": [{"from": "a", "to": "b"}],
}


def _client(app: FastAPI, email: str = "wf@example.com") -> TestClient:
    c = TestClient(app, raise_server_exceptions=False)
    c.post("/api/v1/auth/signup", json={"email": email, "password": "supersecret123"})
    c.post("/api/v1/auth/login", json={"email": email, "password": "supersecret123"})
    return c


def test_create_and_get_workflow(app: FastAPI, clean_db: None) -> None:
    c = _client(app)
    created = c.post("/api/v1/workflows", json={"name": "wf1"})
    assert created.status_code == 201
    wid = created.json()["id"]

    got = c.get(f"/api/v1/workflows/{wid}")
    assert got.status_code == 200
    assert got.json()["name"] == "wf1"


def test_mint_valid_version(app: FastAPI, clean_db: None) -> None:
    c = _client(app)
    wid = c.post("/api/v1/workflows", json={"name": "wf"}).json()["id"]

    resp = c.post(f"/api/v1/workflows/{wid}/versions", json={"graph": GOOD_GRAPH})
    assert resp.status_code == 201
    body = resp.json()
    assert body["version_no"] == 1
    assert body["graph"] == GOOD_GRAPH

    # the workflow now points at this version
    wf = c.get(f"/api/v1/workflows/{wid}").json()
    assert wf["current_version_id"] == body["id"]


def test_graph_validation_error_has_locators(app: FastAPI, clean_db: None) -> None:
    c = _client(app)
    wid = c.post("/api/v1/workflows", json={"name": "wf"}).json()["id"]

    bad = {"nodes": [{"key": "a", "type": "nope", "config": {}}], "edges": []}
    resp = c.post(f"/api/v1/workflows/{wid}/versions", json={"graph": bad})
    assert resp.status_code == 422
    error = resp.json()["error"]
    assert error["code"] == "validation_error"
    codes = {d["code"] for d in error["details"]}
    assert "unknown_task_type" in codes
    assert all("field" in d and "issue" in d for d in error["details"])


def test_cycle_rejected_via_api(app: FastAPI, clean_db: None) -> None:
    c = _client(app)
    wid = c.post("/api/v1/workflows", json={"name": "wf"}).json()["id"]
    cyclic = {
        "nodes": [
            {"key": "a", "type": "delay", "config": {"delay_ms": 1}},
            {"key": "b", "type": "delay", "config": {"delay_ms": 1}},
        ],
        "edges": [{"from": "a", "to": "b"}, {"from": "b", "to": "a"}],
    }
    resp = c.post(f"/api/v1/workflows/{wid}/versions", json={"graph": cyclic})
    assert resp.status_code == 422
    assert "cycle_detected" in {d["code"] for d in resp.json()["error"]["details"]}


def test_version_is_immutable(app: FastAPI, clean_db: None) -> None:
    c = _client(app)
    wid = c.post("/api/v1/workflows", json={"name": "wf"}).json()["id"]
    vid = c.post(f"/api/v1/workflows/{wid}/versions", json={"graph": GOOD_GRAPH}).json()["id"]

    # there is no endpoint that mutates a version in place
    assert c.patch(f"/api/v1/workflows/{wid}/versions/{vid}", json={"graph": {}}).status_code in (
        404,
        405,
    )
    assert c.put(f"/api/v1/workflows/{wid}/versions/{vid}", json={"graph": {}}).status_code in (
        404,
        405,
    )


def test_list_and_get_versions(app: FastAPI, clean_db: None) -> None:
    c = _client(app)
    wid = c.post("/api/v1/workflows", json={"name": "wf"}).json()["id"]

    v1 = c.post(f"/api/v1/workflows/{wid}/versions", json={"graph": GOOD_GRAPH}).json()
    v2 = c.post(f"/api/v1/workflows/{wid}/versions", json={"graph": GOOD_GRAPH}).json()
    assert v1["version_no"] == 1
    assert v2["version_no"] == 2

    listing = c.get(f"/api/v1/workflows/{wid}/versions").json()["data"]
    assert [v["version_no"] for v in listing] == [1, 2]

    got = c.get(f"/api/v1/workflows/{wid}/versions/{v1['id']}")
    assert got.status_code == 200
    assert got.json()["version_no"] == 1


def test_cross_tenant_workflow_denied(app: FastAPI, clean_db: None) -> None:
    alice = _client(app, "alice@wf.com")
    bob = _client(app, "bob@wf.com")

    wid = alice.post("/api/v1/workflows", json={"name": "secret"}).json()["id"]

    assert bob.get(f"/api/v1/workflows/{wid}").status_code == 404
    assert (
        bob.post(f"/api/v1/workflows/{wid}/versions", json={"graph": GOOD_GRAPH}).status_code == 404
    )
    assert bob.get("/api/v1/workflows").json()["data"] == []


def test_workflow_requires_auth(app: FastAPI, clean_db: None) -> None:
    anon = TestClient(app, raise_server_exceptions=False)
    assert anon.get("/api/v1/workflows").status_code == 401
