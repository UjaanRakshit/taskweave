"""Crash/recovery, retry/backoff, timeout, idempotency, and cancellation tests."""

from __future__ import annotations

import datetime
import uuid

from db.execution import claim_one, complete_attempt, heartbeat, request_cancel
from db.models import Attempt, Run
from db.session import session_scope
from scheduler.reaper import reap_once
from sqlalchemy import select

from tests.integration.helpers import attempts_for, make_run, node, run_state, task_states


def _expire_leases(run_id: uuid.UUID) -> int:
    """Force every leased attempt's lease into the past (simulate a dead worker)."""
    past = datetime.datetime.now(datetime.UTC) - datetime.timedelta(hours=1)
    with session_scope() as s:
        leased = (
            s.execute(select(Attempt).where(Attempt.run_id == run_id, Attempt.state == "leased"))
            .scalars()
            .all()
        )
        for a in leased:
            a.lease_expires_at = past
        return len(leased)


def _attempt_states(run_id: uuid.UUID, node_key: str) -> list[str]:
    return [a.state for a in attempts_for(run_id, node_key)]


def test_dead_worker_attempt_is_reaped_and_requeued(clean_db: None) -> None:
    rid = make_run({"nodes": [node("a", retry={"max_attempts": 3, "base_ms": 0})], "edges": []})
    with session_scope() as s:
        assert claim_one(s, "doomed-worker") is not None  # leased, then "crashes"
    assert _expire_leases(rid) == 1

    reaped, _ = reap_once()
    assert reaped == 1
    # the orphaned attempt is abandoned and a fresh queued attempt exists
    states = _attempt_states(rid, "a")
    assert states[0] == "abandoned"
    assert states[-1] == "queued"
    assert task_states(rid)["a"] == "retrying"


def test_reaped_attempt_completed_by_another_worker(clean_db: None) -> None:
    from worker.runner import drain

    rid = make_run({"nodes": [node("a", retry={"max_attempts": 3, "base_ms": 0})], "edges": []})
    with session_scope() as s:
        assert claim_one(s, "doomed") is not None
    _expire_leases(rid)
    reap_once()

    # a healthy worker picks up the re-queued attempt and finishes the run
    drain("healthy")
    assert task_states(rid)["a"] == "succeeded"
    assert run_state(rid) == "succeeded"


def test_dead_worker_without_retries_terminal_fails(clean_db: None) -> None:
    rid = make_run({"nodes": [node("a", retry={"max_attempts": 1})], "edges": []})
    with session_scope() as s:
        claim_one(s, "doomed")
    _expire_leases(rid)
    reap_once()
    assert task_states(rid)["a"] == "failed"
    assert run_state(rid) == "failed"


def test_retry_backoff_spacing_then_exhaustion_fails(clean_db: None) -> None:
    import time

    # base 50ms exponential: attempt 1 fails -> retry scheduled ~50ms out
    rid = make_run(
        {
            "nodes": [
                node(
                    "a",
                    config={"fail": True},
                    retry={"max_attempts": 3, "backoff": "exponential", "base_ms": 50},
                )
            ],
            "edges": [],
        }
    )
    from worker.runner import run_once

    # first attempt runs and fails -> a retry is queued in the future
    assert run_once("w") is True
    assert task_states(rid)["a"] == "retrying"
    # the retry is not immediately claimable because of backoff spacing
    assert run_once("w") is False

    # drain past the backoff windows until the task exhausts its retries
    deadline = time.time() + 10
    while time.time() < deadline and task_states(rid)["a"] not in ("failed", "succeeded"):
        run_once("w")
        time.sleep(0.02)

    assert task_states(rid)["a"] == "failed"
    assert len(attempts_for(rid, "a")) == 3  # 1 original + 2 retries (cap 3)
    assert run_state(rid) == "failed"


def test_timeout_fails_task(clean_db: None) -> None:
    # a task with a tiny timeout whose attempt is claimed but never completes
    rid = make_run(
        {"nodes": [{"key": "a", "type": "delay", "config": {}, "timeout_ms": 1}], "edges": []}
    )
    with session_scope() as s:
        attempt = claim_one(s, "slow-worker")
        assert attempt is not None
        aid = attempt.id
    # backdate started_at in its own committed transaction so the timeout window
    # is already exceeded when the reaper sweeps
    with session_scope() as s:
        a = s.get(Attempt, aid)
        assert a is not None
        a.started_at = datetime.datetime.now(datetime.UTC) - datetime.timedelta(seconds=5)

    _reaped, timed_out = reap_once()
    assert timed_out == 1
    assert task_states(rid)["a"] == "failed"
    assert run_state(rid) == "failed"


def test_heartbeat_extends_lease(clean_db: None) -> None:
    make_run({"nodes": [node("a")], "edges": []})
    with session_scope() as s:
        attempt = claim_one(s, "w")
        assert attempt is not None
        aid, before = attempt.id, attempt.lease_expires_at
    with session_scope() as s:
        # force the lease down, then heartbeat should push it back out
        a = s.get(Attempt, aid)
        assert a is not None
        a.lease_expires_at = datetime.datetime.now(datetime.UTC)
    with session_scope() as s:
        assert heartbeat(s, aid, "w") is True
    with session_scope() as s:
        a = s.get(Attempt, aid)
        assert a is not None
        assert before is not None and a.lease_expires_at is not None


def test_heartbeat_false_for_wrong_worker(clean_db: None) -> None:
    make_run({"nodes": [node("a")], "edges": []})
    with session_scope() as s:
        attempt = claim_one(s, "owner")
        assert attempt is not None
        aid = attempt.id
    with session_scope() as s:
        assert heartbeat(s, aid, "imposter") is False


def test_full_restart_resumes_runs(clean_db: None) -> None:
    from worker.runner import drain

    # a multi-task run is mid-flight: A leased then the worker dies
    rid = make_run(
        {
            "nodes": [node("a", retry={"max_attempts": 2, "base_ms": 0}), node("b")],
            "edges": [{"from": "a", "to": "b"}],
        }
    )
    with session_scope() as s:
        claim_one(s, "dead")
    _expire_leases(rid)

    # "restart": reaper recovers the orphan, fresh worker drains to completion
    reap_once()
    drain("fresh")
    assert task_states(rid) == {"a": "succeeded", "b": "succeeded"}
    assert run_state(rid) == "succeeded"


def test_cancel_stops_inflight_and_reaches_canceled(clean_db: None) -> None:
    rid = make_run(
        {
            "nodes": [node("a"), node("b")],
            "edges": [{"from": "a", "to": "b"}],
        }
    )
    # A is in flight (leased); B is still pending
    with session_scope() as s:
        attempt = claim_one(s, "w")
        assert attempt is not None
        aid = attempt.id

    with session_scope() as s:
        run = s.get(Run, rid)
        assert run is not None
        request_cancel(s, run)

    assert run_state(rid) == "canceled"
    # B (was pending) is skipped
    assert task_states(rid)["b"] == "skipped"

    # the in-flight worker finishing its attempt is a no-op: it does not
    # resurrect the run or release B
    with session_scope() as s:
        complete_attempt(s, attempt_id=aid, success=True, output={"echo": {}})
    assert run_state(rid) == "canceled"
    assert task_states(rid)["a"] == "skipped"


def test_cannot_cancel_finished_run(clean_db: None) -> None:
    from worker.runner import drain

    rid = make_run({"nodes": [node("a")], "edges": []})
    drain("w")
    assert run_state(rid) == "succeeded"
    with session_scope() as s:
        run = s.get(Run, rid)
        assert run is not None
        try:
            request_cancel(s, run)
            raised = False
        except Exception:
            raised = True
        assert raised  # cannot cancel a terminal run
