"""Run trigger and read endpoints."""

from __future__ import annotations

import uuid

from common.errors import NotFoundError, ValidationError
from db.execution import materialize_run
from db.repositories import RunRepo, TaskRepo, WorkflowRepo, WorkflowVersionRepo
from db.session import get_db
from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from api.deps import Actor, get_actor
from api.schemas import (
    RunListResponse,
    RunResponse,
    RunTriggerRequest,
    TaskListResponse,
    TaskResponse,
)

router = APIRouter(prefix="/api/v1", tags=["runs"])


@router.post(
    "/workflows/{workflow_id}/runs",
    response_model=RunResponse,
    status_code=status.HTTP_201_CREATED,
)
def trigger_run(
    workflow_id: uuid.UUID,
    body: RunTriggerRequest,
    actor: Actor = Depends(get_actor),
    db: Session = Depends(get_db),
) -> RunResponse:
    workflow = WorkflowRepo(db).get(actor.tenant_id, workflow_id)
    if workflow is None:
        raise NotFoundError("workflow not found")

    version_id = body.version_id or workflow.current_version_id
    if version_id is None:
        raise ValidationError("workflow has no version to run")

    version = WorkflowVersionRepo(db).get(actor.tenant_id, version_id)
    if version is None or version.workflow_id != workflow.id:
        raise NotFoundError("version not found")

    run = materialize_run(
        db,
        tenant_id=actor.tenant_id,
        workflow_id=workflow.id,
        version=version,
        trigger="api" if actor.kind == "api_key" else "manual",
        created_by=str(actor.api_key_id or actor.user_id),
    )
    return RunResponse.model_validate(run)


@router.get("/runs", response_model=RunListResponse)
def list_runs(
    actor: Actor = Depends(get_actor),
    db: Session = Depends(get_db),
) -> RunListResponse:
    runs = RunRepo(db).list_recent(actor.tenant_id)
    return RunListResponse(data=[RunResponse.model_validate(r) for r in runs], next_cursor=None)


@router.get("/runs/{run_id}", response_model=RunResponse)
def get_run(
    run_id: uuid.UUID,
    actor: Actor = Depends(get_actor),
    db: Session = Depends(get_db),
) -> RunResponse:
    run = RunRepo(db).get(actor.tenant_id, run_id)
    if run is None:
        raise NotFoundError("run not found")
    return RunResponse.model_validate(run)


@router.get("/runs/{run_id}/tasks", response_model=TaskListResponse)
def list_run_tasks(
    run_id: uuid.UUID,
    actor: Actor = Depends(get_actor),
    db: Session = Depends(get_db),
) -> TaskListResponse:
    run = RunRepo(db).get(actor.tenant_id, run_id)
    if run is None:
        raise NotFoundError("run not found")
    tasks = TaskRepo(db).list_for_run(actor.tenant_id, run.id)
    return TaskListResponse(data=[TaskResponse.model_validate(t) for t in tasks], next_cursor=None)
