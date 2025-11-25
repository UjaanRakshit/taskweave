"""The execution engine: materialize, claim, complete, release, recover, wait.

DB-coupled (operates on a Session) but defers every state-change decision to
libs/core. Callers wrap each function in a session_scope so it commits as one
transaction. One Postgres transaction per state change means concurrent
completions cannot race into double-scheduling or lost wake-ups, and the FOR
UPDATE SKIP LOCKED claim means two workers never run the same attempt.
"""

from __future__ import annotations

import datetime
import uuid
from typing import Any

from common.metrics import (
    observe_claim_latency,
    observe_task_duration,
    record_callback_consumed,
    record_lease_expiry,
    record_retry,
    record_run_outcome,
    record_timeout,
)
from core.retry import compute_backoff, should_retry
from core.states import (
    TASK_TERMINAL,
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

from db.models import Attempt, Callback, Run, Task, TaskDependency, WorkflowVersion

LEASE_SECONDS = 30


def _utcnow() -> datetime.datetime:
    return datetime.datetime.now(datetime.UTC)


def upstream_outputs(session: Session, task: Task) -> dict[str, Any]:
    """Merge the outputs of this task's upstream tasks, keyed by node_key.

    Branch conditions, transform sources, and HTTP templating read from this.
    """
    deps = list(
        session.execute(
            select(TaskDependency).where(TaskDependency.to_task_id == task.id)
        ).scalars()
    )
    merged: dict[str, Any] = {}
    for dep in deps:
        src = session.get(Task, dep.from_task_id)
        if src is not None and src.output is not None:
            merged[src.node_key] = src.output
    return merged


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
    session.add(
        Attempt(
            tenant_id=task.tenant_id,
            task_id=task.id,
            run_id=task.run_id,
            attempt_no=task.attempts_count,
            state=AttemptState.QUEUED,
            scheduled_for=func.now() + datetime.timedelta(milliseconds=delay_ms),
            # stable across every attempt of this task so a retried/requeued
            # attempt is deduplicated by a side-effecting downstream (TDD 4.4)
            idempotency_key=str(task.id),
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
    # how long the attempt waited in the queue past its scheduled time
    if attempt.started_at is not None and attempt.scheduled_for is not None:
        waited = (attempt.started_at - attempt.scheduled_for).total_seconds()
        if waited >= 0:
            observe_claim_latency(waited)
    return attempt


def heartbeat(session: Session, attempt_id: uuid.UUID, worker_id: str) -> bool:
    """Extend a leased attempt's lease. Returns False if the worker should stop.

    Returns False if the attempt is no longer leased by this worker (reaped) or
    the run was canceled, which is how cooperative cancellation reaches a worker.
    """
    attempt = session.get(Attempt, attempt_id, with_for_update=True)
    if attempt is None or AttemptState(attempt.state) != AttemptState.LEASED:
        return False
    if attempt.worker_id != worker_id:
        return False
    run = session.get(Run, attempt.run_id)
    if run is not None and (run.cancel_requested or RunState(run.state) == RunState.CANCELED):
        return False
    now = _utcnow()
    attempt.heartbeat_at = now
    attempt.lease_expires_at = now + datetime.timedelta(seconds=LEASE_SECONDS)
    session.flush()
    return True


def _lock_attempt_and_task(
    session: Session, attempt_id: uuid.UUID
) -> tuple[Attempt, Task, Run] | None:
    """Lock the attempt + task + run for an outcome apply, or None if not leased.

    Also handles a canceled run: discards the in-flight result and returns None.
    """
    attempt = session.get(Attempt, attempt_id, with_for_update=True)
    assert attempt is not None
    if AttemptState(attempt.state) != AttemptState.LEASED:
        return None
    task = session.execute(
        select(Task).where(Task.id == attempt.task_id).with_for_update()
    ).scalar_one()
    run = session.get(Run, attempt.run_id)
    assert run is not None
    if run.cancel_requested or RunState(run.state) == RunState.CANCELED:
        attempt.state = AttemptState.ABANDONED
        attempt.finished_at = _utcnow()
        if TaskState(task.state) == TaskState.RUNNING:
            assert_task_transition(TaskState.RUNNING, TaskState.SKIPPED)
            task.state = TaskState.SKIPPED
        session.flush()
        return None
    return attempt, task, run


def complete_attempt(
    session: Session,
    *,
    attempt_id: uuid.UUID,
    success: bool,
    output: dict[str, Any],
    retryable: bool = True,
) -> None:
    """Finish an attempt and release downstream work, all in one transaction.

    A no-op if the attempt is no longer LEASED (already finished or reaped), so a
    late or duplicate completion never double-runs downstream work. retryable is
    honored only on failure: a non-retryable failure terminal-fails immediately.
    """
    locked = _lock_attempt_and_task(session, attempt_id)
    if locked is None:
        return
    attempt, task, _run = locked

    if success:
        assert_attempt_transition(AttemptState(attempt.state), AttemptState.SUCCEEDED)
        attempt.state = AttemptState.SUCCEEDED
        attempt.finished_at = _utcnow()
        if attempt.started_at is not None:
            observe_task_duration((attempt.finished_at - attempt.started_at).total_seconds())
        assert_task_transition(TaskState(task.state), TaskState.SUCCEEDED)
        task.state = TaskState.SUCCEEDED
        task.output = output
        _release(session, task)
    else:
        assert_attempt_transition(AttemptState(attempt.state), AttemptState.FAILED)
        attempt.state = AttemptState.FAILED
        attempt.error = output
        attempt.finished_at = _utcnow()
        _handle_task_failure(session, task, retryable=retryable)

    _recompute_run(session, task.run_id)
    session.flush()


def park_until(session: Session, *, attempt_id: uuid.UUID, wake_at: datetime.datetime) -> None:
    """Park a task WAITING until wake_at (Delay/Timer). The attempt's job is done."""
    locked = _lock_attempt_and_task(session, attempt_id)
    if locked is None:
        return
    attempt, task, _run = locked
    assert_attempt_transition(AttemptState(attempt.state), AttemptState.SUCCEEDED)
    attempt.state = AttemptState.SUCCEEDED
    attempt.finished_at = _utcnow()
    assert_task_transition(TaskState(task.state), TaskState.WAITING)
    task.state = TaskState.WAITING
    task.wake_at = wake_at
    session.flush()


def park_for_callback(
    session: Session, *, attempt_id: uuid.UUID, token: str, expires_at: datetime.datetime
) -> None:
    """Park a task WAITING for an external callback (Webhook). Creates the token."""
    locked = _lock_attempt_and_task(session, attempt_id)
    if locked is None:
        return
    attempt, task, _run = locked
    assert_attempt_transition(AttemptState(attempt.state), AttemptState.SUCCEEDED)
    attempt.state = AttemptState.SUCCEEDED
    attempt.finished_at = _utcnow()
    assert_task_transition(TaskState(task.state), TaskState.WAITING)
    task.state = TaskState.WAITING
    session.add(
        Callback(
            tenant_id=task.tenant_id,
            task_id=task.id,
            run_id=task.run_id,
            token=token,
            expires_at=expires_at,
        )
    )
    session.flush()


def apply_branch(
    session: Session, *, attempt_id: uuid.UUID, selected: list[str], output: dict[str, Any]
) -> None:
    """Succeed a branch task and record which downstream node keys are selected."""
    locked = _lock_attempt_and_task(session, attempt_id)
    if locked is None:
        return
    attempt, task, _run = locked
    assert_attempt_transition(AttemptState(attempt.state), AttemptState.SUCCEEDED)
    attempt.state = AttemptState.SUCCEEDED
    attempt.finished_at = _utcnow()
    assert_task_transition(TaskState(task.state), TaskState.SUCCEEDED)
    task.state = TaskState.SUCCEEDED
    task.output = {**output, "_selected": selected}
    _release(session, task)
    _recompute_run(session, task.run_id)
    session.flush()


def _handle_task_failure(session: Session, task: Task, retryable: bool = True) -> None:
    """Retry the task if allowed and attempts remain, else fail it and release."""
    if retryable and should_retry(task.attempts_count, task.max_attempts):
        retry_no = task.attempts_count
        delay = compute_backoff(
            task.backoff_strategy, retry_no, task.backoff_base_ms, task.backoff_max_ms
        )
        assert_task_transition(TaskState(task.state), TaskState.RETRYING)
        task.state = TaskState.RETRYING
        task.attempts_count += 1
        record_retry()
        # DB-clock schedule (see _make_ready); backoff delay is added in DB time
        session.add(
            Attempt(
                tenant_id=task.tenant_id,
                task_id=task.id,
                run_id=task.run_id,
                attempt_no=task.attempts_count,
                state=AttemptState.QUEUED,
                scheduled_for=func.now() + datetime.timedelta(milliseconds=delay),
                idempotency_key=str(task.id),
            )
        )
    else:
        assert_task_transition(TaskState(task.state), TaskState.FAILED)
        task.state = TaskState.FAILED
        _release(session, task)


def _branch_selected(task: Task) -> set[str] | None:
    if task.type != "branch":
        return None
    out = task.output or {}
    sel = out.get("_selected")
    return {str(k) for k in sel} if isinstance(sel, list) else set()


def _release(session: Session, completed: Task) -> None:
    """Resolve a terminal task's outgoing edges and ready/skip downstream tasks.

    Downstream task rows are locked FOR UPDATE so two upstream completions of the
    same join node serialize: each re-reads the now-committed edge resolutions and
    only one finds all edges resolved, so the join is enqueued exactly once. For a
    branch task, edges to unselected node keys resolve UNSATISFIED so those paths
    skip.
    """
    worklist: list[Task] = [completed]
    while worklist:
        task = worklist.pop()
        succeeded = TaskState(task.state) == TaskState.SUCCEEDED
        selected = _branch_selected(task)
        out_deps = list(
            session.execute(
                select(TaskDependency).where(TaskDependency.from_task_id == task.id)
            ).scalars()
        )
        downstream_ids: set[uuid.UUID] = set()
        for dep in out_deps:
            if TaskState(task.state) == TaskState.SKIPPED:
                dep.resolution = EdgeResolution.UNSATISFIED
            elif selected is not None:
                dst = session.get(Task, dep.to_task_id)
                taken = dst is not None and dst.node_key in selected
                dep.resolution = EdgeResolution.SATISFIED if taken else EdgeResolution.UNSATISFIED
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
            record_run_outcome(new_state.value)


def reap_expired_leases(session: Session) -> int:
    """Abandon attempts whose lease expired and re-queue or terminal-fail them.

    The crash-recovery sweep: a dead worker stops heartbeating, its lease lapses,
    and the orphaned attempt becomes a fresh queued one (retries remaining) or a
    terminal failure. SKIP LOCKED lets many reapers run without contention.
    """
    rows = (
        session.execute(
            select(Attempt)
            .where(Attempt.state == AttemptState.LEASED, Attempt.lease_expires_at < func.now())
            .with_for_update(skip_locked=True)
        )
        .scalars()
        .all()
    )
    reaped = 0
    affected_runs: set[uuid.UUID] = set()
    for attempt in rows:
        task = session.execute(
            select(Task).where(Task.id == attempt.task_id).with_for_update()
        ).scalar_one()
        assert_attempt_transition(AttemptState(attempt.state), AttemptState.ABANDONED)
        attempt.state = AttemptState.ABANDONED
        attempt.finished_at = _utcnow()
        if attempt.error is None:
            attempt.error = {"error": "lease_expired"}
        if _run_is_canceled(session, attempt.run_id):
            if TaskState(task.state) == TaskState.RUNNING:
                assert_task_transition(TaskState.RUNNING, TaskState.SKIPPED)
                task.state = TaskState.SKIPPED
        else:
            _handle_task_failure(session, task)
        affected_runs.add(attempt.run_id)
        reaped += 1
    session.flush()
    for run_id in affected_runs:
        _recompute_run(session, run_id)
    session.flush()
    if reaped:
        record_lease_expiry(reaped)
    return reaped


def reap_timeouts(session: Session) -> int:
    """Fail leased attempts whose task exceeded its timeout_ms (wall-clock)."""
    rows = (
        session.execute(
            select(Attempt, Task)
            .join(Task, Task.id == Attempt.task_id)
            .where(
                Attempt.state == AttemptState.LEASED,
                Task.timeout_ms.is_not(None),
                Attempt.started_at.is_not(None),
                func.extract("epoch", func.now() - Attempt.started_at) * 1000 > Task.timeout_ms,
            )
            .with_for_update(skip_locked=True, of=Attempt)
        )
    ).all()
    timed_out = 0
    affected_runs: set[uuid.UUID] = set()
    for attempt, _task in rows:
        task = session.execute(
            select(Task).where(Task.id == attempt.task_id).with_for_update()
        ).scalar_one()
        assert_attempt_transition(AttemptState(attempt.state), AttemptState.FAILED)
        attempt.state = AttemptState.FAILED
        attempt.finished_at = _utcnow()
        attempt.error = {"error": "timeout"}
        if _run_is_canceled(session, attempt.run_id):
            if TaskState(task.state) == TaskState.RUNNING:
                assert_task_transition(TaskState.RUNNING, TaskState.SKIPPED)
                task.state = TaskState.SKIPPED
        else:
            _handle_task_failure(session, task)
        affected_runs.add(attempt.run_id)
        timed_out += 1
    session.flush()
    for run_id in affected_runs:
        _recompute_run(session, run_id)
    session.flush()
    if timed_out:
        record_timeout(timed_out)
    return timed_out


def wake_timers(session: Session) -> int:
    """Resume WAITING delay/timer tasks whose wake_at has passed. No worker held."""
    rows = (
        session.execute(
            select(Task)
            .where(
                Task.state == TaskState.WAITING,
                Task.wake_at.is_not(None),
                Task.wake_at < func.now(),
            )
            .with_for_update(skip_locked=True)
        )
        .scalars()
        .all()
    )
    woken = 0
    affected_runs: set[uuid.UUID] = set()
    for task in rows:
        if _run_is_canceled(session, task.run_id):
            continue
        assert_task_transition(TaskState(task.state), TaskState.SUCCEEDED)
        task.state = TaskState.SUCCEEDED
        if task.output is None:
            task.output = {"woken": True}
        task.wake_at = None
        _release(session, task)
        affected_runs.add(task.run_id)
        woken += 1
    session.flush()
    for run_id in affected_runs:
        _recompute_run(session, run_id)
    session.flush()
    return woken


def expire_callbacks(session: Session) -> int:
    """Fail WAITING webhook tasks whose callback token expired unconsumed."""
    rows = (
        session.execute(
            select(Callback)
            .where(Callback.consumed_at.is_(None), Callback.expires_at < func.now())
            .with_for_update(skip_locked=True)
        )
        .scalars()
        .all()
    )
    expired = 0
    affected_runs: set[uuid.UUID] = set()
    for cb in rows:
        task = session.execute(
            select(Task).where(Task.id == cb.task_id).with_for_update()
        ).scalar_one()
        cb.consumed_at = _utcnow()
        if TaskState(task.state) != TaskState.WAITING:
            continue
        assert_task_transition(TaskState.WAITING, TaskState.FAILED)
        task.state = TaskState.FAILED
        task.output = {"error": "callback_expired"}
        _release(session, task)
        affected_runs.add(cb.run_id)
        expired += 1
    session.flush()
    for run_id in affected_runs:
        _recompute_run(session, run_id)
    session.flush()
    return expired


def resume_callback(session: Session, *, token: str, payload: dict[str, Any]) -> str:
    """Resume a WAITING webhook task from its callback token.

    Returns "ok", "not_found", "expired", or "consumed". The token is single-use:
    a second resume returns "consumed". Locks the callback row so two concurrent
    callbacks cannot both resume the task.
    """
    cb = session.execute(
        select(Callback).where(Callback.token == token).with_for_update()
    ).scalar_one_or_none()
    if cb is None:
        return "not_found"
    if cb.consumed_at is not None:
        return "consumed"
    if cb.expires_at < _utcnow():
        return "expired"

    task = session.execute(
        select(Task).where(Task.id == cb.task_id).with_for_update()
    ).scalar_one()
    if TaskState(task.state) != TaskState.WAITING:
        return "consumed"

    cb.consumed_at = _utcnow()
    assert_task_transition(TaskState.WAITING, TaskState.SUCCEEDED)
    task.state = TaskState.SUCCEEDED
    task.output = {"callback": payload}
    _release(session, task)
    _recompute_run(session, task.run_id)
    session.flush()
    record_callback_consumed()
    return "ok"


def request_cancel(session: Session, run: Run) -> None:
    """Mark a run canceled and stop scheduling new work for it.

    Sets cancel_requested so in-flight workers stop at their next heartbeat, drops
    not-yet-claimed queued attempts to abandoned, and skips tasks that have not
    reached a terminal state. In-flight (leased) attempts are left to finish or be
    reaped; their late completion is a no-op once the run is CANCELED.
    """
    assert_run_transition(RunState(run.state), RunState.CANCELED)
    run.cancel_requested = True
    run.state = RunState.CANCELED
    run.finished_at = _utcnow()
    record_run_outcome("canceled")

    queued = (
        session.execute(
            select(Attempt)
            .where(Attempt.run_id == run.id, Attempt.state == AttemptState.QUEUED)
            .with_for_update()
        )
        .scalars()
        .all()
    )
    for attempt in queued:
        attempt.state = AttemptState.ABANDONED
        attempt.finished_at = _utcnow()

    tasks = (
        session.execute(select(Task).where(Task.run_id == run.id).with_for_update())
        .scalars()
        .all()
    )
    for task in tasks:
        state = TaskState(task.state)
        if state not in TASK_TERMINAL and state != TaskState.RUNNING:
            assert_task_transition(state, TaskState.SKIPPED)
            task.state = TaskState.SKIPPED
    session.flush()


def _run_is_canceled(session: Session, run_id: uuid.UUID) -> bool:
    run = session.get(Run, run_id)
    return run is not None and (run.cancel_requested or RunState(run.state) == RunState.CANCELED)
