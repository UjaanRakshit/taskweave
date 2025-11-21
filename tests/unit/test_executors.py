"""Executor dispatch unit tests.

Executors are pure (config, upstream) -> Outcome, so they need no DB. We assert
each task type maps to the right Outcome and that the universal test hooks fire.
"""

from __future__ import annotations

from core.outcomes import Fail, SelectBranch, Succeed, WaitForCallback, WaitUntil
from worker.executors import execute


def test_unknown_type_succeeds() -> None:
    assert isinstance(execute("mystery", {}, {}, 1, "k"), Succeed)


def test_fail_hook() -> None:
    assert isinstance(execute("delay", {"fail": True}, {}, 1, "k"), Fail)


def test_fail_times_hook() -> None:
    assert isinstance(execute("delay", {"fail_times": 2}, {}, 1, "k"), Fail)
    assert isinstance(execute("delay", {"fail_times": 2}, {}, 2, "k"), Fail)
    assert isinstance(execute("delay", {"fail_times": 2}, {}, 3, "k"), Succeed)


def test_delay_parks_when_positive() -> None:
    assert isinstance(execute("delay", {"delay_ms": 1000}, {}, 1, "k"), WaitUntil)


def test_delay_zero_succeeds_immediately() -> None:
    assert isinstance(execute("delay", {"delay_ms": 0}, {}, 1, "k"), Succeed)


def test_branch_selects() -> None:
    out = execute("branch", {"cases": [{"when": "true", "to": ["x"]}]}, {}, 1, "k")
    assert isinstance(out, SelectBranch)
    assert out.selected == ["x"]


def test_webhook_waits_for_callback() -> None:
    out = execute("webhook_wait", {}, {}, 1, "k")
    assert isinstance(out, WaitForCallback)
    assert out.token
    assert out.expires_at is not None


def test_transform_succeeds() -> None:
    out = execute("transform_map", {"source": "u.rows"}, {"u": {"rows": [1, 2, 3]}}, 1, "k")
    assert isinstance(out, Succeed)
    assert out.output["count"] == 3


def test_transform_over_cap_fails_terminally() -> None:
    out = execute("transform_map", {"source": "u.rows"}, {"u": {"rows": list(range(200))}}, 1, "k")
    assert isinstance(out, Fail)
    assert out.retryable is False


def test_http_ssrf_blocked_is_terminal() -> None:
    out = execute("http", {"url": "http://127.0.0.1/x"}, {}, 1, "k")
    assert isinstance(out, Fail)
    assert out.retryable is False
