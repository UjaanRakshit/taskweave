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

task_retries = Counter(
    "taskweave_task_retries_total",
    "Task attempts re-queued after a retryable failure",
)

lease_expiries = Counter(
    "taskweave_lease_expiries_total",
    "Leased attempts reaped after their lease expired (dead workers)",
)

task_timeouts = Counter(
    "taskweave_task_timeouts_total",
    "Leased attempts failed for exceeding their task timeout",
)

run_outcomes = Counter(
    "taskweave_run_outcomes_total",
    "Runs reaching a terminal state by outcome",
    ["outcome"],
)


def record_auth(method: str, result: str) -> None:
    """method is 'session' or 'api_key'; result is 'success' or 'failure'."""
    auth_attempts.labels(method=method, result=result).inc()


def record_retry(count: int = 1) -> None:
    task_retries.inc(count)


def record_lease_expiry(count: int = 1) -> None:
    lease_expiries.inc(count)


def record_timeout(count: int = 1) -> None:
    task_timeouts.inc(count)


def record_run_outcome(outcome: str) -> None:
    """outcome is 'succeeded', 'failed', or 'canceled'."""
    run_outcomes.labels(outcome=outcome).inc()


scheduler_enqueues = Counter(
    "taskweave_scheduler_enqueues_total",
    "Runs enqueued by the cron scheduler",
)

callbacks_consumed = Counter(
    "taskweave_callbacks_consumed_total",
    "Webhook callback tokens successfully consumed",
)

fanout_children = Counter(
    "taskweave_fanout_children_total",
    "Child items produced by transform/map fan-out",
)


def record_scheduler_enqueue(count: int = 1) -> None:
    scheduler_enqueues.inc(count)


def record_callback_consumed(count: int = 1) -> None:
    callbacks_consumed.inc(count)


def record_fanout(count: int = 1) -> None:
    fanout_children.inc(count)


def render_latest() -> tuple[bytes, str]:
    """Return the Prometheus exposition payload and its content type."""
    return generate_latest(), CONTENT_TYPE_LATEST
