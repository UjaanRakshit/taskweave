"""Prometheus metrics. Counters are module-level singletons.

Features add their own metrics here as they land (Conventions: metrics ship in
the same milestone as the behavior). M1 tracks auth attempts by method and
result so the /metrics endpoint can report auth successes and failures.
"""

from __future__ import annotations

from prometheus_client import CONTENT_TYPE_LATEST, Counter, generate_latest

auth_attempts = Counter(
    "taskweave_auth_attempts_total",
    "Authentication attempts by method and result",
    ["method", "result"],
)


def record_auth(method: str, result: str) -> None:
    """method is 'session' or 'api_key'; result is 'success' or 'failure'."""
    auth_attempts.labels(method=method, result=result).inc()


def render_latest() -> tuple[bytes, str]:
    """Return the Prometheus exposition payload and its content type."""
    return generate_latest(), CONTENT_TYPE_LATEST
