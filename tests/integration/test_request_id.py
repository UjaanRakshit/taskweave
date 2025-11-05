"""Tests that the request_id is assigned, echoed, and reaches the logs."""

from __future__ import annotations

import io
import json
import logging

import structlog
from common.middleware import REQUEST_ID_HEADER, RequestIdMiddleware
from fastapi import FastAPI
from fastapi.testclient import TestClient


def _capture_buffer() -> io.StringIO:
    buf = io.StringIO()
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.JSONRenderer(),
        ],
        logger_factory=structlog.PrintLoggerFactory(file=buf),
        wrapper_class=structlog.make_filtering_bound_logger(logging.INFO),
        cache_logger_on_first_use=False,
    )
    return buf


def test_request_id_in_response_header(client: TestClient) -> None:
    resp = client.get("/healthz")
    assert resp.headers.get(REQUEST_ID_HEADER)


def test_inbound_request_id_is_preserved(client: TestClient) -> None:
    resp = client.get("/healthz", headers={REQUEST_ID_HEADER: "my-trace-id"})
    assert resp.headers[REQUEST_ID_HEADER] == "my-trace-id"


def test_request_id_propagates_to_logs() -> None:
    buf = _capture_buffer()
    app = FastAPI()
    app.add_middleware(RequestIdMiddleware)

    @app.get("/log")
    def _log() -> dict[str, bool]:
        structlog.get_logger("test").info("inside_request")
        return {"ok": True}

    with TestClient(app) as test_client:
        resp = test_client.get("/log")

    request_id = resp.headers[REQUEST_ID_HEADER]
    lines = [line for line in buf.getvalue().splitlines() if line.strip()]
    matching = [json.loads(line) for line in lines if "inside_request" in line]
    assert matching, "expected a log line emitted during the request"
    assert matching[0]["request_id"] == request_id

    structlog.reset_defaults()
