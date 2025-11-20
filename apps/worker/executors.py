"""Per-type task execution. Run by the worker; may do I/O (HTTP).

Each executor returns a pure core.outcomes value; the engine applies it in a
transaction. Universal test hooks (config "fail" / "fail_times") are honored for
every type so the M3/M4 orchestration tests keep working. A "delay" task with no
positive delay_ms just succeeds (the trivial-work stub the earlier milestones
relied on); a positive delay_ms parks it.
"""

from __future__ import annotations

import datetime
import secrets
from typing import Any

import httpx
from common.metrics import record_fanout
from core import branch, ssrf, transform
from core.outcomes import Fail, Outcome, SelectBranch, Succeed, WaitForCallback, WaitUntil

HTTP_TIMEOUT_SECONDS = 10.0
WEBHOOK_DEFAULT_TTL_MS = 24 * 60 * 60 * 1000


def _utcnow() -> datetime.datetime:
    return datetime.datetime.now(datetime.UTC)


def execute(
    task_type: str,
    config: dict[str, Any],
    upstream: dict[str, Any],
    attempt_no: int,
    idempotency_key: str | None,
) -> Outcome:
    """Run a task body and return its outcome."""
    # universal test hooks, honored for every type (preserve M3/M4 behavior)
    fail_times = config.get("fail_times")
    if isinstance(fail_times, int) and attempt_no <= fail_times:
        return Fail({"error": f"forced failure on attempt {attempt_no}"})
    if config.get("fail"):
        return Fail({"error": "forced failure"})

    if task_type == "delay":
        return _run_delay(config)
    if task_type == "http":
        return _run_http(config, idempotency_key)
    if task_type == "branch":
        return _run_branch(config, upstream)
    if task_type == "transform_map":
        return _run_transform(config, upstream)
    if task_type == "webhook_wait":
        return _run_webhook(config)
    # default: trivial success (covers M3/M4 delay-with-empty-config stubs)
    return Succeed({"echo": config})


def _run_delay(config: dict[str, Any]) -> Outcome:
    delay_ms = config.get("delay_ms")
    if isinstance(delay_ms, int | float) and not isinstance(delay_ms, bool) and delay_ms > 0:
        wake_at = _utcnow() + datetime.timedelta(milliseconds=float(delay_ms))
        return WaitUntil(wake_at=wake_at)
    return Succeed({})


def _run_http(config: dict[str, Any], idempotency_key: str | None) -> Outcome:
    url = str(config.get("url", ""))
    allow_private = bool(config.get("allow_private", False))
    blocked = ssrf.check_url(url, allow_private=allow_private)
    if blocked is not None:
        return Fail({"error": "ssrf_blocked", "detail": blocked}, retryable=False)

    method = str(config.get("method", "GET")).upper()
    headers = dict(config.get("headers") or {})
    # forward a stable idempotency key so a retried attempt is deduped downstream
    if idempotency_key and "Idempotency-Key" not in headers:
        headers["Idempotency-Key"] = idempotency_key
    body = config.get("body")

    try:
        resp = httpx.request(
            method, url, headers=headers, json=body, timeout=HTTP_TIMEOUT_SECONDS
        )
    except httpx.TimeoutException:
        return Fail({"error": "http_timeout"}, retryable=True)
    except httpx.HTTPError as exc:
        return Fail({"error": "http_error", "detail": str(exc)}, retryable=True)

    out = {"status_code": resp.status_code, "body": resp.text[:64_000]}
    if 200 <= resp.status_code < 300:
        return Succeed(out)
    # 5xx is transient (retryable); 4xx is the caller's fault (terminal)
    return Fail({**out, "error": "http_status"}, retryable=resp.status_code >= 500)


def _run_branch(config: dict[str, Any], upstream: dict[str, Any]) -> Outcome:
    selected = branch.select_branches(config, upstream)
    return SelectBranch(selected=selected, output={"selected": selected})


def _run_transform(config: dict[str, Any], upstream: dict[str, Any]) -> Outcome:
    items, error = transform.map_items(config, upstream)
    if error is not None:
        return Fail({"error": "fanout", "detail": error}, retryable=False)
    assert items is not None
    record_fanout(len(items))
    return Succeed({"items": items, "count": len(items)})


def _run_webhook(config: dict[str, Any]) -> Outcome:
    ttl_ms = config.get("timeout_ms", WEBHOOK_DEFAULT_TTL_MS)
    ttl = float(ttl_ms) if isinstance(ttl_ms, int | float) and not isinstance(ttl_ms, bool) else WEBHOOK_DEFAULT_TTL_MS
    expires_at = _utcnow() + datetime.timedelta(milliseconds=ttl)
    return WaitForCallback(token=secrets.token_urlsafe(32), expires_at=expires_at)
