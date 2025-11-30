"""M6 metrics: /metrics exposes the full operational series (TDD section 8)."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.testclient import TestClient

_EXPECTED_SERIES = [
    "erebus_claim_latency_seconds",
    "erebus_task_duration_seconds",
    "erebus_attempts_in_flight",
    "erebus_queue_depth",
    "erebus_ws_connections",
    "erebus_rate_limit_hits_total",
    "erebus_task_retries_total",
    "erebus_lease_expiries_total",
    "erebus_run_outcomes_total",
]


def test_metrics_endpoint_exposes_expected_series(app: FastAPI, clean_db: None) -> None:
    c = TestClient(app, raise_server_exceptions=False)
    body = c.get("/metrics").text
    for series in _EXPECTED_SERIES:
        assert series in body, f"missing metric series: {series}"
