"""Run execution tests: materialization, completion, release, terminal state."""

from __future__ import annotations

import uuid

from db.models import Attempt, Run, TaskDependency
from db.session import session_scope
from sqlalchemy import select
from worker.runner import drain

from tests.integration.helpers import attempts_for, edge, make_run, node, run_state, task_states


def _attempt_count(run_id: uuid.UUID, node_key: str) -> int:
    return len(attempts_for(run_id, node_key))


def test_materialization_initial_states(clean_db: None) -> None:
    rid = make_run({"nodes": [node("a"), node("b")], "edges": [edge("a", "b")]})
    assert task_states(rid) == {"a": "ready", "b": "pending"}
    assert run_state(rid) == "running"
    with session_scope() as s:
        attempts = list(s.execute(select(Attempt).where(Attempt.run_id == rid)).scalars())
        assert len(attempts) == 1
        assert attempts[0].state == "queued"
        deps = list(s.execute(select(TaskDependency).where(TaskDependency.run_id == rid)).scalars())
        assert len(deps) == 1
        assert deps[0].resolution == "unresolved"


def test_linear_run_completes(clean_db: None) -> None:
    rid = make_run({"nodes": [node("a"), node("b")], "edges": [edge("a", "b")]})
    drain("w")
    assert task_states(rid) == {"a": "succeeded", "b": "succeeded"}
    assert run_state(rid) == "succeeded"


def test_diamond_release_runs_join_once(clean_db: None) -> None:
    graph = {
        "nodes": [node("a"), node("b"), node("c"), node("d")],
        "edges": [edge("a", "b"), edge("a", "c"), edge("b", "d"), edge("c", "d")],
    }
    rid = make_run(graph)
    drain("w")
    assert task_states(rid) == {
        "a": "succeeded",
        "b": "succeeded",
        "c": "succeeded",
        "d": "succeeded",
    }
    assert _attempt_count(rid, "d") == 1
    assert run_state(rid) == "succeeded"


def test_intolerant_failure_cascades_skip(clean_db: None) -> None:
    rid = make_run(
        {"nodes": [node("a", config={"fail": True}), node("b")], "edges": [edge("a", "b")]}
    )
    drain("w")
    assert task_states(rid) == {"a": "failed", "b": "skipped"}
    assert run_state(rid) == "failed"


def test_tolerated_failure_releases_downstream(clean_db: None) -> None:
    rid = make_run(
        {
            "nodes": [node("a", config={"fail": True}), node("b")],
            "edges": [edge("a", "b", cof=True)],
        }
    )
    drain("w")
    assert task_states(rid) == {"a": "failed", "b": "succeeded"}
    assert run_state(rid) == "succeeded"


def test_cascade_skip_is_transitive(clean_db: None) -> None:
    graph = {
        "nodes": [node("a", config={"fail": True}), node("b"), node("c")],
        "edges": [edge("a", "b"), edge("b", "c")],
    }
    rid = make_run(graph)
    drain("w")
    assert task_states(rid) == {"a": "failed", "b": "skipped", "c": "skipped"}
    assert run_state(rid) == "failed"


def test_run_finishes_failed_when_unrecoverable(clean_db: None) -> None:
    rid = make_run({"nodes": [node("a", config={"fail": True})], "edges": []})
    drain("w")
    assert task_states(rid) == {"a": "failed"}
    assert run_state(rid) == "failed"


def test_complete_is_idempotent(clean_db: None) -> None:
    from db.execution import claim_one, complete_attempt

    rid = make_run({"nodes": [node("a")], "edges": []})
    with session_scope() as s:
        attempt = claim_one(s, "w")
        assert attempt is not None
        aid = attempt.id

    with session_scope() as s:
        complete_attempt(s, attempt_id=aid, success=True, output={"ok": 1})
    # a second completion of the same attempt is a no-op, not an error
    with session_scope() as s:
        complete_attempt(s, attempt_id=aid, success=True, output={"ok": 2})

    assert task_states(rid) == {"a": "succeeded"}
    assert _attempt_count(rid, "a") == 1
    assert run_state(rid) == "succeeded"


def test_retry_then_succeed(clean_db: None) -> None:
    rid = make_run(
        {
            "nodes": [node("a", config={"fail_times": 1}, retry={"max_attempts": 3, "base_ms": 0})],
            "edges": [],
        }
    )
    drain("w")
    states = [a.state for a in attempts_for(rid, "a")]
    assert states == ["failed", "succeeded"]
    assert task_states(rid)["a"] == "succeeded"
    assert run_state(rid) == "succeeded"


def test_retry_exhaustion_fails(clean_db: None) -> None:
    rid = make_run(
        {
            "nodes": [node("a", config={"fail": True}, retry={"max_attempts": 2, "base_ms": 0})],
            "edges": [],
        }
    )
    drain("w")
    atts = attempts_for(rid, "a")
    assert len(atts) == 2
    assert all(a.state == "failed" for a in atts)
    assert task_states(rid)["a"] == "failed"
    assert run_state(rid) == "failed"


def test_run_appears_in_listing(clean_db: None) -> None:
    rid = make_run({"nodes": [node("a")], "edges": []})
    with session_scope() as s:
        run = s.get(Run, rid)
        assert run is not None
        assert run.trigger == "manual"
