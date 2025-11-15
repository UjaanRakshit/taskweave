"""Shared helpers for execution integration tests (not collected by pytest)."""

from __future__ import annotations

import uuid
from typing import Any

from db.execution import materialize_run
from db.models import Attempt, Run, Task
from db.repositories import TenantRepo, WorkflowRepo, WorkflowVersionRepo
from db.session import session_scope
from sqlalchemy import select


def node(
    key: str,
    *,
    type: str = "delay",
    config: dict[str, Any] | None = None,
    retry: dict[str, Any] | None = None,
) -> dict[str, Any]:
    n: dict[str, Any] = {"key": key, "type": type, "config": config or {}}
    if retry is not None:
        n["retry"] = retry
    return n


def edge(src: str, dst: str, cof: bool = False) -> dict[str, Any]:
    return {"from": src, "to": dst, "continue_on_failure": cof}


def make_run(graph: dict[str, Any]) -> uuid.UUID:
    with session_scope() as s:
        tenant = TenantRepo(s).create()
        wf = WorkflowRepo(s).create(tenant.id, "wf")
        vno = WorkflowVersionRepo(s).next_version_no(wf.id)
        ver = WorkflowVersionRepo(s).create(tenant.id, wf.id, vno, graph)
        run = materialize_run(
            s,
            tenant_id=tenant.id,
            workflow_id=wf.id,
            version=ver,
            trigger="manual",
            created_by="test",
        )
        return run.id


def task_states(run_id: uuid.UUID) -> dict[str, str]:
    with session_scope() as s:
        rows = s.execute(select(Task.node_key, Task.state).where(Task.run_id == run_id)).all()
        return {key: state for key, state in rows}


def run_state(run_id: uuid.UUID) -> str:
    with session_scope() as s:
        run = s.get(Run, run_id)
        assert run is not None
        return run.state


def attempts_for(run_id: uuid.UUID, node_key: str) -> list[Attempt]:
    with session_scope() as s:
        task = s.execute(
            select(Task).where(Task.run_id == run_id, Task.node_key == node_key)
        ).scalar_one()
        return list(
            s.execute(
                select(Attempt).where(Attempt.task_id == task.id).order_by(Attempt.attempt_no)
            ).scalars()
        )
