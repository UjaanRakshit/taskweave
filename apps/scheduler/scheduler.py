"""Cron scheduler: a single leader enqueues due runs.

Many scheduler replicas may run; they contend for a Postgres transaction-level
advisory lock so only the leader enqueues for a given tick. Enqueue is also made
idempotent on (schedule_id, fire_time) via the run idempotency key, so even if
leadership churns mid-tick a schedule never double-fires.
"""

from __future__ import annotations

import datetime

from common.metrics import record_scheduler_enqueue
from core.cron import next_fire
from db.execution import materialize_run
from db.models import Run, Schedule, Workflow, WorkflowVersion
from sqlalchemy import select, text
from sqlalchemy.orm import Session

# arbitrary constant key for the scheduler's advisory lock
_SCHEDULER_LOCK_KEY = 0x7A5C_4ED0


def _utcnow() -> datetime.datetime:
    return datetime.datetime.now(datetime.UTC)


def _try_leader(session: Session) -> bool:
    """Acquire the transaction-scoped advisory lock; True if we are the leader."""
    got = session.execute(
        text("SELECT pg_try_advisory_xact_lock(:k)"), {"k": _SCHEDULER_LOCK_KEY}
    ).scalar()
    return bool(got)


def enqueue_due(session: Session, now: datetime.datetime | None = None) -> int:
    """If leader, enqueue a run for each due, enabled schedule. Returns count.

    Advances next_fire_at and stamps last_fired_at. The run carries an idempotency
    key of "schedule:{id}:{fire_time}" so a duplicate tick is a no-op.
    """
    if not _try_leader(session):
        return 0
    now = now or _utcnow()

    due = (
        session.execute(
            select(Schedule).where(
                Schedule.enabled.is_(True),
                Schedule.next_fire_at.is_not(None),
                Schedule.next_fire_at <= now,
            )
        )
        .scalars()
        .all()
    )

    enqueued = 0
    for sched in due:
        fire_time = sched.next_fire_at
        assert fire_time is not None
        workflow = session.get(Workflow, sched.workflow_id)
        if workflow is None or workflow.current_version_id is None:
            # nothing runnable; still advance so we don't spin on this schedule
            sched.last_fired_at = now
            sched.next_fire_at = next_fire(sched.cron, now)
            continue
        version = session.get(WorkflowVersion, workflow.current_version_id)
        assert version is not None

        idem = f"schedule:{sched.id}:{fire_time.isoformat()}"
        existing = session.execute(
            select(Run).where(Run.tenant_id == sched.tenant_id, Run.idempotency_key == idem)
        ).scalar_one_or_none()
        if existing is None:
            materialize_run(
                session,
                tenant_id=sched.tenant_id,
                workflow_id=workflow.id,
                version=version,
                trigger="schedule",
                created_by="scheduler",
                idempotency_key=idem,
            )
            enqueued += 1

        sched.last_fired_at = now
        sched.next_fire_at = next_fire(sched.cron, now)

    session.flush()
    if enqueued:
        record_scheduler_enqueue(enqueued)
    return enqueued
