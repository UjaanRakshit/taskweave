"""Run-level idempotent trigger and the per-attempt idempotency-key contract."""

from __future__ import annotations

from db.execution import claim_one
from db.models import Attempt
from db.session import session_scope
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select

from tests.integration.helpers import attempts_for, make_run, node


def _authed(app: FastAPI, email: str = "runidem@example.com") -> TestClient:
    c = TestClient(app, raise_server_exceptions=False)
    c.post("/api/v1/auth/signup", json={"email": email, "password": "supersecret123"})
    c.post("/api/v1/auth/login", json={"email": email, "password": "supersecret123"})
    return c


def _workflow_with_version(c: TestClient) -> str:
    wid = c.post("/api/v1/workflows", json={"name": "wf"}).json()["id"]
    graph = {"nodes": [{"key": "a", "type": "delay", "config": {"delay_ms": 10}}], "edges": []}
    c.post(f"/api/v1/workflows/{wid}/versions", json={"graph": graph})
    return wid


def test_duplicate_trigger_idempotency_key_returns_same_run(app: FastAPI, clean_db: None) -> None:
    c = _authed(app)
    wid = _workflow_with_version(c)
    headers = {"Idempotency-Key": "trigger-once"}

    first = c.post(f"/api/v1/workflows/{wid}/runs", json={}, headers=headers)
    assert first.status_code == 201
    second = c.post(f"/api/v1/workflows/{wid}/runs", json={}, headers=headers)
    assert second.status_code == 200
    assert first.json()["id"] == second.json()["id"]

    # exactly one run exists
    runs = c.get("/api/v1/runs").json()["data"]
    assert len(runs) == 1


def test_distinct_keys_create_distinct_runs(app: FastAPI, clean_db: None) -> None:
    c = _authed(app)
    wid = _workflow_with_version(c)
    r1 = c.post(f"/api/v1/workflows/{wid}/runs", json={}, headers={"Idempotency-Key": "k1"})
    r2 = c.post(f"/api/v1/workflows/{wid}/runs", json={}, headers={"Idempotency-Key": "k2"})
    assert r1.json()["id"] != r2.json()["id"]
    assert len(c.get("/api/v1/runs").json()["data"]) == 2


def test_no_double_effect_on_requeue(clean_db: None) -> None:
    """A reaped attempt and its requeue share a stable idempotency key.

    This is the at-least-once + idempotent-effect contract: the downstream
    service dedupes on the forwarded key, so re-running an attempt after a crash
    does not double-apply the effect. The HTTP-specific assertion lands in M5;
    here we prove the key is stable across attempts of the same task.
    """
    import datetime

    rid = make_run({"nodes": [node("a", retry={"max_attempts": 3, "base_ms": 0})], "edges": []})
    with session_scope() as s:
        claim_one(s, "doomed")
        leased = (
            s.execute(select(Attempt).where(Attempt.run_id == rid, Attempt.state == "leased"))
            .scalars()
            .all()
        )
        for a in leased:
            a.lease_expires_at = datetime.datetime.now(datetime.UTC) - datetime.timedelta(hours=1)

    from scheduler.reaper import reap_once

    reap_once()

    keys = {a.idempotency_key for a in attempts_for(rid, "a")}
    assert len(keys) == 1  # every attempt of the task carries the same key
    assert next(iter(keys)) is not None
