"""Error envelope shape tests."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_error_envelope_shape(client: TestClient) -> None:
    # the debug boom route raises an unhandled error; the handler must turn it
    # into the standard envelope, never a stack trace
    resp = client.get("/api/v1/debug/boom")
    assert resp.status_code == 500
    body = resp.json()
    assert set(body.keys()) == {"error"}
    error = body["error"]
    assert error["code"] == "internal_error"
    assert isinstance(error["message"], str)
    assert error["details"] == []
    assert error["request_id"] is not None


def test_not_found_uses_envelope(client: TestClient) -> None:
    resp = client.get("/api/v1/does-not-exist")
    assert resp.status_code == 404
    error = resp.json()["error"]
    assert error["code"] == "http_error"
    assert "request_id" in error
