"""API key lifecycle tests (require a real Postgres)."""

from __future__ import annotations

from common.security import sha256_hex
from db.models import ApiKey
from db.session import session_scope
from fastapi.testclient import TestClient
from sqlalchemy import select

EMAIL = "bob@example.com"
PASSWORD = "supersecret123"


def _login(client: TestClient) -> None:
    client.post("/api/v1/auth/signup", json={"email": EMAIL, "password": PASSWORD})
    client.post("/api/v1/auth/login", json={"email": EMAIL, "password": PASSWORD})


def test_api_key_secret_returned_once_then_hashed(client: TestClient, clean_db: None) -> None:
    _login(client)
    resp = client.post("/api/v1/api-keys", json={"name": "ci"})
    assert resp.status_code == 201
    secret = resp.json()["secret"]
    assert secret.startswith("tw_")

    # the raw secret is never stored, only its hash
    with session_scope() as s:
        key = s.execute(select(ApiKey)).scalar_one()
        assert key.key_hash == sha256_hex(secret)
        assert key.key_hash != secret

    # listing keys never re-exposes the secret
    listing = client.get("/api/v1/api-keys")
    assert listing.status_code == 200
    entries = listing.json()["data"]
    assert len(entries) == 1
    assert "secret" not in entries[0]


def test_api_key_authenticates_request(client: TestClient, clean_db: None) -> None:
    _login(client)
    secret = client.post("/api/v1/api-keys", json={"name": "ci"}).json()["secret"]

    client.cookies.clear()
    resp = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {secret}"})
    assert resp.status_code == 200
    assert resp.json()["kind"] == "api_key"


def test_revoked_api_key_rejected(client: TestClient, clean_db: None) -> None:
    _login(client)
    created = client.post("/api/v1/api-keys", json={"name": "ci"}).json()
    secret = created["secret"]

    assert client.delete(f"/api/v1/api-keys/{created['id']}").status_code == 204

    client.cookies.clear()
    resp = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {secret}"})
    assert resp.status_code == 401


def test_bad_api_key_rejected(client: TestClient, clean_db: None) -> None:
    resp = client.get("/api/v1/auth/me", headers={"Authorization": "Bearer tw_notarealkey"})
    assert resp.status_code == 401
