"""Metrics endpoint tests."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_metrics_endpoint_ok(client: TestClient) -> None:
    resp = client.get("/metrics")
    assert resp.status_code == 200
    assert "taskweave_auth_attempts_total" in resp.text


def test_metrics_counts_auth_failure(client: TestClient, clean_db: None) -> None:
    # a failed login records a session auth failure
    client.post("/api/v1/auth/login", json={"email": "ghost@x.com", "password": "whatever123"})
    body = client.get("/metrics").text
    line = [
        ln
        for ln in body.splitlines()
        if ln.startswith("taskweave_auth_attempts_total{")
        and 'method="session"' in ln
        and 'result="failure"' in ln
    ]
    assert line, "expected a session/failure auth counter series"
    # the series value is the trailing float; it must be at least 1
    assert float(line[0].rsplit(" ", 1)[1]) >= 1.0


def test_metrics_counts_auth_success(client: TestClient, clean_db: None) -> None:
    client.post("/api/v1/auth/signup", json={"email": "ok@x.com", "password": "supersecret123"})
    client.post("/api/v1/auth/login", json={"email": "ok@x.com", "password": "supersecret123"})
    body = client.get("/metrics").text
    line = [
        ln
        for ln in body.splitlines()
        if ln.startswith("taskweave_auth_attempts_total{")
        and 'method="session"' in ln
        and 'result="success"' in ln
    ]
    assert line, "expected a session/success auth counter series"
    assert float(line[0].rsplit(" ", 1)[1]) >= 1.0
