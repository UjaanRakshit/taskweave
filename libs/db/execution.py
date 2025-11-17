"""The execution engine: materialize runs, claim work, complete, release.

DB-coupled (operates on a Session) but defers every state-change decision to
libs/core. Callers wrap each function in a session_scope so it commits as one
transaction. This is the heart of the project: one Postgres transaction per state
change means concurrent completions cannot race into double-scheduling or lost
wake-ups, and the FOR UPDATE SKIP LOCKED claim means two workers never run the
same attempt.
"""

from __future__ import annotations

import datetime
import uuid
from typing import Any

from core.retry import compute_backoff, should_retry
from core.states import (
    AttemptState,
    EdgeResolution,
    RunState,
    TaskState,
    assert_attempt_transition,
    assert_run_transition,
    assert_task_transition,
    compute_run_state,
    eligibility,
    resolve_edge,
)
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from db.models import Attempt, Run, Task, TaskDependency, WorkflowVersion

LEASE_SECONDS = 30


def _utcnow() -> datetime.datetime:
    return datetime.datetime.now(datetime.UTC)


def execute_task_body(task: Task, attempt_no: int) -> tuple[bool, dict[str, Any]]:
    """Trivial task executor for M3.

    Real task types arrive in M5. Test hooks via node config: {"fail": true}
    always fails, {"fail_times": n} fails the first n attempts then succeeds.
    """
    config = task.config or {}
    fail_times = config.get("fail_times")
    if isinstance(fail_times, int) and attempt_no <= fail_times:
        return False, {"error": f"forced failure on attempt {attempt_no}"}
    if config.get("fail"):
        return False, {"error": "forced failure"}
    return True, {"echo": config}


def materialize_run(
    session: Session,
    *,
    tenant_id: uuid.UUID,
    workflow_id: uuid.UUID,
    version: WorkflowVersion,
    trigger: str,
    created_by: str | None,
    idempotency_key: str | None = None,
) -> Run:
    """Build a run's tasks and dependency edges from a version graph.

    Source tasks (no incoming edges) start READY with a queued attempt; the run
    moves PENDING -> RUNNING in the same transaction.
    """
    run = Run(
        tenant_id=tenant_id,
        workflow_id=workflow_id,
        version_id=version.id,
        state=RunState.PENDING,
        trigger=trigger,
        created_by=created_by,
        idempotency_key=idempotency_key,
    )
    session.add(run)
    session.flush()

    graph = version.graph if isinstance(version.graph, dict) else {}
    raw_nodes = graph.get("nodes", [])
    raw_edges = graph.get("edges", [])
    nodes: list[dict[str, Any]] = raw_nodes if isinstance(raw_nodes, list) else []
    edges: list[dict[str, Any]] = raw_edges if isinstance(raw_edges, list) else []

    key_to_task: dict[str, Task] = {}
    for node in nodes:
        retry = node.get("retry") or {}
        task = Task(
            tenant_id=tenant_id,
            run_id=run.id,
            node_key=node["key"],
            type=node["type"],
            state=TaskState.PENDING,
            config=node.get("config", {}),
            attempts_count=0,
            max_attempts=int(retry.get("max_attempts", 1)),
            backoff_strategy=str(retry.get("backoff", "exponential")),
            backoff_base_ms=int(retry.get("base_ms", 1000)),
            backoff_max_ms=int(retry.get("max_ms", 60000)),
            timeout_ms=node.get("timeout_ms"),
        )
        session.add(task)
        key_to_task[node["key"]] = task
    session.flush()

    has_incoming: set[str] = set()
    for edge in edges:
        src = key_to_task[edge["from"]]
        dst = key_to_task[edge["to"]]
        has_incoming.add(edge["to"])
        session.add(
            TaskDependency(
                tenant_id=tenant_id,
                run_id=run.id,
                from_task_id=src.id,
                to_task_id=dst.id,
                condition=edge.get("condition"),
                continue_on_failure=bool(edge.get("continue_on_failure", False)),
                resolution=EdgeResolution.UNRESOLVED,
            )
        )

    for key, task in key_to_task.items():
        if key not in has_incoming:
            _make_ready(session, task)

    assert_run_transition(RunState.PENDING, RunState.RUNNING)
    run.state = RunState.RUNNING
    run.started_at = _utcnow()
    session.flush()
    return run


def _make_ready(session: Session, task: Task, delay_ms: int = 0) -> None:
    assert_task_transition(TaskState(task.state), TaskState.READY)
    task.state = TaskState.READY
    task.attempts_count += 1
    # schedule against the DB clock (now()), never the host clock: claim_one
    # compares scheduled_for to the DB's now(), and the two clocks can differ by
    # tens of ms, which would otherwise make a fresh attempt briefly unclaimable.
    scheduled_for = func.now() + datetime.timedelta(milliseconds=delay_ms)
    session.add(
        Attempt(
            tenant_id=task.tenant_id,
            task_id=task.id,
            run_id=task.run_id,
            attempt_no=task.attempts_count,
            state=AttemptState.QUEUED,
            scheduled_for=scheduled_for,
        )
    )


_CLAIM_SQL = text(
    """
    UPDATE attempts
    SET state = 'leased', worker_id = :worker_id,
        lease_expires_at = now() + (:lease || ' seconds')::interval,
        heartbeat_at = now(), started_at = COALESCE(started_at, now())
    WHERE id = (
        SELECT id FROM attempts
        WHERE state = 'queued' AND scheduled_for <= now()
        ORDER BY scheduled_for
        FOR UPDATE SKIP LOCKED
        LIMIT 1
    )
    RETURNING id
    """
)


def claim_one(session: Session, worker_id: str) -> Attempt | None:
    """Atomically lease one queued attempt. Returns None if the queue is empty.

    FOR UPDATE SKIP LOCKED guarantees two workers never grab the same row.
    """
    row = session.execute(_CLAIM_SQL, {"worker_id": worker_id, "lease": str(LEASE_SECONDS)}).first()
    if row is None:
        return None

    attempt = session.get(Attempt, row[0])
    assert attempt is not None
    task = session.get(Task, attempt.task_id)
    assert task is not None
    assert_task_transition(TaskState(task.state), TaskState.RUNNING)
    task.state = TaskState.RUNNING
    session.flush()
    return attempt


def complete_attempt(
    session: Session, *, attempt_id: uuid.UUID, success: bool, output: dict[str, Any]
) -> None:
    """Finish an attempt and release downstream work, all in one transaction.

    Completing an attempt that is no longer LEASED (e.g. already finished, or
    abandoned by a reaper in M4) is a no-op, so a late or duplicate completion
    never double-runs downstream work.
    """
    attempt = session.get(Attempt, attempt_id, with_for_update=True)
    assert attempt is not None
    if AttemptState(attempt.state) != AttemptState.LEASED:
        return
    task = session.execute(
        select(Task).where(Task.id == attempt.task_id).with_for_update()
    ).scalar_one()

    if success:
        assert_attempt_transition(AttemptState(attempt.state), AttemptState.SUCCEEDED)
        attempt.state = AttemptState.SUCCEEDED
        attempt.finished_at = _utcnow()
        assert_task_transition(TaskState(task.state), TaskState.SUCCEEDED)
        task.state = TaskState.SUCCEEDED
        task.output = output
        _release(session, task)
    else:
        assert_attempt_transition(AttemptState(attempt.state), AttemptState.FAILED)
        attempt.state = AttemptState.FAILED
        attempt.error = output
        attempt.finished_at = _utcnow()
        _handle_task_failure(session, task)

    _recompute_run(session, task.run_id)
    session.flush()


def _handle_task_failure(session: Session, task: Task) -> None:
    """Retry the task if attempts remain, otherwise fail it and release edges."""
    if should_retry(task.attempts_count, task.max_attempts):
        retry_no = task.attempts_count
        delay = compute_backoff(
            task.backoff_strategy, retry_no, task.backoff_base_ms, task.backoff_max_ms
        )
        assert_task_transition(TaskState(task.state), TaskState.RETRYING)
        task.state = TaskState.RETRYING
        task.attempts_count += 1
        # DB-clock schedule (see _make_ready); backoff delay is added in DB time
        session.add(
            Attempt(
                tenant_id=task.tenant_id,
                task_id=task.id,
                run_id=task.run_id,
                attempt_no=task.attempts_count,
                state=AttemptState.QUEUED,
                scheduled_for=func.now() + datetime.timedelta(milliseconds=delay),
            )
        )
    else:
        assert_task_transition(TaskState(task.state), TaskState.FAILED)
        task.state = TaskState.FAILED
        _release(session, task)


def _release(session: Session, completed: Task) -> None:
    """Resolve a terminal task's outgoing edges and ready/skip downstream tasks.

    Downstream task rows are locked FOR UPDATE so two upstream completions of the
    same join node serialize: each re-reads the now-committed edge resolutions and
    only one finds all edges resolved, so the join is enqueued exactly once.
    """
    worklist: list[Task] = [completed]
    while worklist:
        task = worklist.pop()
        succeeded = TaskState(task.state) == TaskState.SUCCEEDED
        out_deps = list(
            session.execute(
                select(TaskDependency).where(TaskDependency.from_task_id == task.id)
            ).scalars()
        )
        downstream_ids: set[uuid.UUID] = set()
        for dep in out_deps:
            if TaskState(task.state) == TaskState.SKIPPED:
                dep.resolution = EdgeResolution.UNSATISFIED
            else:
                dep.resolution = resolve_edge(succeeded, dep.continue_on_failure)
            downstream_ids.add(dep.to_task_id)
        session.flush()

        for tid in downstream_ids:
            downstream = session.execute(
                select(Task).where(Task.id == tid).with_for_update()
            ).scalar_one()
            if TaskState(downstream.state) != TaskState.PENDING:
                continue
            incoming = [
                EdgeResolution(d.resolution)
                for d in session.execute(
                    select(TaskDependency).where(TaskDependency.to_task_id == tid)
                ).scalars()
            ]
            decision = eligibility(incoming)
            if decision == "ready":
                _make_ready(session, downstream)
            elif decision == "skip":
                assert_task_transition(TaskState(downstream.state), TaskState.SKIPPED)
                downstream.state = TaskState.SKIPPED
                worklist.append(downstream)
        session.flush()


def _recompute_run(session: Session, run_id: uuid.UUID) -> None:
    run = session.execute(select(Run).where(Run.id == run_id).with_for_update()).scalar_one()
    if RunState(run.state) in (RunState.SUCCEEDED, RunState.FAILED, RunState.CANCELED):
        return

    tasks = list(session.execute(select(Task).where(Task.run_id == run_id)).scalars())
    states = [TaskState(t.state) for t in tasks]

    has_fatal = False
    for t in tasks:
        if TaskState(t.state) != TaskState.FAILED:
            continue
        out_deps = list(
            session.execute(
                select(TaskDependency).where(TaskDependency.from_task_id == t.id)
            ).scalars()
        )
        # a failed task is fatal to the run unless every outgoing edge tolerated it
        if not out_deps or any(
            EdgeResolution(d.resolution) == EdgeResolution.UNSATISFIED for d in out_deps
        ):
            has_fatal = True
            break

    new_state = compute_run_state(states, has_fatal)
    if new_state != RunState(run.state):
        assert_run_transition(RunState(run.state), new_state)
        run.state = new_state
        if new_state in (RunState.SUCCEEDED, RunState.FAILED):
            run.finished_at = _utcnow()
