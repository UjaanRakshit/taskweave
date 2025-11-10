"""Tenant isolation tests (require a real Postgres)."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.testclient import TestClient


def _client_for(app: FastAPI, email: str) -> TestClient:
    c = TestClient(app, raise_server_exceptions=False)
    c.post("/api/v1/auth/signup", json={"email": email, "password": "supersecret123"})
    c.post("/api/v1/auth/login", json={"email": email, "password": "supersecret123"})
    return c


def test_cross_tenant_read_denied(app: FastAPI, clean_db: None) -> None:
    alice = _client_for(app, "alice@a.com")
    bob = _client_for(app, "bob@b.com")

    alice.post("/api/v1/api-keys", json={"name": "a1"})
    alice.post("/api/v1/api-keys", json={"name": "a2"})
    bob.post("/api/v1/api-keys", json={"name": "b1"})

    # each tenant sees only its own keys
    assert len(alice.get("/api/v1/api-keys").json()["data"]) == 2
    assert len(bob.get("/api/v1/api-keys").json()["data"]) == 1


def test_cross_tenant_write_denied(app: FastAPI, clean_db: None) -> None:
    alice = _client_for(app, "alice2@a.com")
    bob = _client_for(app, "bob2@b.com")

    key = alice.post("/api/v1/api-keys", json={"name": "alice-key"}).json()

    # bob is a different tenant and must not be able to revoke alice's key
    resp = bob.delete(f"/api/v1/api-keys/{key['id']}")
    assert resp.status_code == 404
