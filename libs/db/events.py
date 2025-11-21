"""Emit real-time events when run/task state durably changes.

Hooks the SQLAlchemy session lifecycle: at flush we record which runs and tasks
changed state (building the event payload while attributes are loaded), and only
after the transaction commits do we publish them to Redis. Publishing after
commit guarantees a subscriber never sees an event for a change that rolled back.

Registered on the Session class once at import, so every session (API request,
worker loop, scheduler tick) emits events with no per-callsite wiring. Pure
fan-out: a publish failure is swallowed in common.events, never breaks the write.
"""

from __future__ import annotations

from typing import Any

from common.events import publish_event
from sqlalchemy import event
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import get_history

from db.models import Run, Task

_PENDING_KEY = "tw_pending_events"


def _run_payload(run: Run) -> dict[str, Any]:
    return {
        "type": "run.updated",
        "run_id": str(run.id),
        "run": {
            "id": str(run.id),
            "state": run.state,
            "started_at": run.started_at.isoformat() if run.started_at else None,
            "finished_at": run.finished_at.isoformat() if run.finished_at else None,
        },
    }


def _task_payload(task: Task) -> dict[str, Any]:
    return {
        "type": "task.updated",
        "run_id": str(task.run_id),
        "task": {
            "id": str(task.id),
            "node_key": task.node_key,
            "state": task.state,
            "attempts_count": task.attempts_count,
        },
    }


def _state_changed(obj: Run | Task, is_new: bool) -> bool:
    if is_new:
        return True
    return get_history(obj, "state").has_changes()


def _collect(session: Session) -> None:
    pending: list[dict[str, Any]] = session.info.setdefault(_PENDING_KEY, [])
    for obj in session.new:
        if isinstance(obj, Run):
            pending.append(_run_payload(obj))
        elif isinstance(obj, Task):
            pending.append(_task_payload(obj))
    for obj in session.dirty:
        if isinstance(obj, Run) and _state_changed(obj, is_new=False):
            pending.append(_run_payload(obj))
        elif isinstance(obj, Task) and _state_changed(obj, is_new=False):
            pending.append(_task_payload(obj))


def _publish(session: Session) -> None:
    pending: list[dict[str, Any]] = session.info.pop(_PENDING_KEY, [])
    for ev in pending:
        publish_event(ev["run_id"], ev)


def register_event_listeners() -> None:
    """Idempotently attach the flush/commit listeners to the Session class."""
    if not event.contains(Session, "after_flush", _on_after_flush):
        event.listen(Session, "after_flush", _on_after_flush)
        event.listen(Session, "after_commit", _on_after_commit)


def _on_after_flush(session: Session, flush_context: object) -> None:
    _collect(session)


def _on_after_commit(session: Session) -> None:
    _publish(session)


register_event_listeners()
