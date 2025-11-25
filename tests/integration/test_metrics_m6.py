"""M6 metrics: /metrics exposes the full operational series (TDD section 8)."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.testclient import TestClient

_EXPECTED_SERIES = [
    "taskweave_claim_latency_seconds",
    "taskweave_task_duration_seconds",
    "taskweave_attempts_in_flight",
    "taskweave_queue_depth",
    "taskweave_ws_connections",
    "taskweave_rate_limit_hits_total",
    "taskweave_task_retries_total",
    "taskweave_lease_expiries_total",
    "taskweave_run_outcomes_total",
]


def test_metrics_endpoint_exposes_expected_series(app: FastAPI, clean_db: None) -> None:
    c = TestClient(app, raise_server_exceptions=False)
    body = c.get("/metrics").text
    for series in _EXPECTED_SERIES:
        assert series in body, f"missing metric series: {series}"
