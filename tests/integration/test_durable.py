"""M5 durable execution: timer parking/wake, webhook callbacks, branching.

These drive the engine end to end through the worker (drain) plus the scheduler
sweep (wake_timers) and the public callback resume, asserting that a task can
hold no worker while it waits and still resume correctly. The timer tests force
wake_at into the past via the DB clock so they do not depend on host/DB clock
agreement (which can drift under Docker).
"""

from __future__ import annotations

import datetime

from db.execution import resume_callback, wake_timers
from db.models import Callback, Task
from db.session import session_scope
from sqlalchemy import func, select, update
from worker.runner import drain

from tests.integration.helpers import make_run, run_state, task_states


def _force_due(run_id: object) -> None:
    with session_scope() as s:
        s.execute(
            update(Task)
            .where(Task.run_id == run_id)
            .values(wake_at=func.now() - datetime.timedelta(seconds=1))
        )


def test_delay_task_parks_then_wakes(clean_db: None) -> None:
    rid = make_run(
        {"nodes": [{"key": "d", "type": "delay", "config": {"delay_ms": 5000}}], "edges": []}
    )
    drain("w")
    assert task_states(rid) == {"d": "waiting"}

    _force_due(rid)
    with session_scope() as s:
        assert wake_timers(s) == 1

    assert task_states(rid) == {"d": "succeeded"}
    assert run_state(rid) == "succeeded"


def test_delay_releases_downstream_after_wake(clean_db: None) -> None:
    graph = {
        "nodes": [
            {"key": "d", "type": "delay", "config": {"delay_ms": 5000}},
            {"key": "n", "type": "noop", "config": {}},
        ],
        "edges": [{"from": "d", "to": "n"}],
    }
    rid = make_run(graph)
    drain("w")
    assert task_states(rid) == {"d": "waiting", "n": "pending"}

    _force_due(rid)
    with session_scope() as s:
        wake_timers(s)
    drain("w")

    assert task_states(rid) == {"d": "succeeded", "n": "succeeded"}
    assert run_state(rid) == "succeeded"


def test_webhook_callback_resumes(clean_db: None) -> None:
    rid = make_run({"nodes": [{"key": "h", "type": "webhook_wait", "config": {}}], "edges": []})
    drain("w")
    assert task_states(rid) == {"h": "waiting"}

    with session_scope() as s:
        token = s.execute(select(Callback)).scalar_one().token

    with session_scope() as s:
        assert resume_callback(s, token=token, payload={"ok": 1}) == "ok"
    assert task_states(rid) == {"h": "succeeded"}
    assert run_state(rid) == "succeeded"

    # the token is single use, and an unknown token is not found
    with session_scope() as s:
        assert resume_callback(s, token=token, payload={}) == "consumed"
    with session_scope() as s:
        assert resume_callback(s, token="does-not-exist", payload={}) == "not_found"


def test_branch_selects_one_path_and_skips_other(clean_db: None) -> None:
    graph = {
        "nodes": [
            {
                "key": "b",
                "type": "branch",
                "config": {"cases": [{"when": "true", "to": ["x"]}, {"when": "else", "to": ["y"]}]},
            },
            {"key": "x", "type": "noop", "config": {}},
            {"key": "y", "type": "noop", "config": {}},
        ],
        "edges": [{"from": "b", "to": "x"}, {"from": "b", "to": "y"}],
    }
    rid = make_run(graph)
    drain("w")

    states = task_states(rid)
    assert states["b"] == "succeeded"
    assert states["x"] == "succeeded"
    assert states["y"] == "skipped"
    assert run_state(rid) == "succeeded"
