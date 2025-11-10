"""Auth flow tests (require a real Postgres)."""

from __future__ import annotations

from common.config import get_settings
from db.models import Tenant, User
from db.session import session_scope
from fastapi.testclient import TestClient
from sqlalchemy import select

EMAIL = "alice@example.com"
PASSWORD = "supersecret123"


def _signup(client: TestClient, email: str = EMAIL, password: str = PASSWORD):
    return client.post("/api/v1/auth/signup", json={"email": email, "password": password})


def test_signup_creates_tenant_and_user(client: TestClient, clean_db: None) -> None:
    resp = _signup(client)
    assert resp.status_code == 201
    body = resp.json()
    assert body["email"] == EMAIL
    assert "tenant_id" in body and "id" in body

    with session_scope() as s:
        users = s.execute(select(User)).scalars().all()
        tenants = s.execute(select(Tenant)).scalars().all()
        assert len(users) == 1
        assert len(tenants) == 1
        assert users[0].tenant_id == tenants[0].id


def test_signup_duplicate_email_conflicts(client: TestClient, clean_db: None) -> None:
    _signup(client)
    resp = _signup(client)
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "conflict"


def test_login_sets_session_cookie(client: TestClient, clean_db: None) -> None:
    _signup(client)
    resp = client.post("/api/v1/auth/login", json={"email": EMAIL, "password": PASSWORD})
    assert resp.status_code == 200
    assert get_settings().session_cookie_name in resp.cookies


def test_login_wrong_password_401(client: TestClient, clean_db: None) -> None:
    _signup(client)
    resp = client.post("/api/v1/auth/login", json={"email": EMAIL, "password": "wrongpassword"})
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "unauthorized"


def test_authed_endpoint_without_credentials_401(client: TestClient, clean_db: None) -> None:
    resp = client.get("/api/v1/auth/me")
    assert resp.status_code == 401


def test_me_returns_actor_for_session(client: TestClient, clean_db: None) -> None:
    _signup(client)
    client.post("/api/v1/auth/login", json={"email": EMAIL, "password": PASSWORD})
    resp = client.get("/api/v1/auth/me")
    assert resp.status_code == 200
    assert resp.json()["kind"] == "user"


def test_logout_clears_session(client: TestClient, clean_db: None) -> None:
    _signup(client)
    client.post("/api/v1/auth/login", json={"email": EMAIL, "password": PASSWORD})
    assert client.post("/api/v1/auth/logout").status_code == 204
    client.cookies.clear()
    assert client.get("/api/v1/auth/me").status_code == 401


def test_password_stored_argon2_not_plaintext(client: TestClient, clean_db: None) -> None:
    _signup(client)
    with session_scope() as s:
        user = s.execute(select(User).where(User.email == EMAIL)).scalar_one()
        assert user.password_hash.startswith("$argon2id$")
        assert PASSWORD not in user.password_hash


def test_validation_error_envelope_has_field_details(client: TestClient, clean_db: None) -> None:
    # password too short triggers Pydantic validation -> standard envelope
    resp = client.post("/api/v1/auth/signup", json={"email": "x@y.com", "password": "short"})
    assert resp.status_code == 422
    error = resp.json()["error"]
    assert error["code"] == "validation_error"
    assert error["details"], "expected field-level details"
    assert all("field" in d and "issue" in d for d in error["details"])
