"""Run trigger, read, and cancel endpoints."""

from __future__ import annotations

import uuid

from common.errors import ConflictError, NotFoundError, ValidationError
from core.states import RUN_TERMINAL, RunState
from db.execution import materialize_run, request_cancel
from db.repositories import AttemptRepo, RunRepo, TaskRepo, WorkflowRepo, WorkflowVersionRepo
from db.session import get_db
from fastapi import APIRouter, Depends, Header, Response, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from api.deps import Actor, PageParams, get_actor, get_page_params
from api.schemas import (
    AttemptResponse,
    AuditListResponse,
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
    response: Response,
    actor: Actor = Depends(get_actor),
    db: Session = Depends(get_db),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> RunResponse:
    runs = RunRepo(db)

    # run-level idempotency: a retried trigger with the same key returns the
    # existing run instead of creating a second (TDD 4.5)
    if idempotency_key is not None:
        existing = runs.get_by_idempotency_key(actor.tenant_id, idempotency_key)
        if existing is not None:
            response.status_code = status.HTTP_200_OK
            return RunResponse.model_validate(existing)

    workflow = WorkflowRepo(db).get(actor.tenant_id, workflow_id)
    if workflow is None:
        raise NotFoundError("workflow not found")

    version_id = body.version_id or workflow.current_version_id
    if version_id is None:
        raise ValidationError("workflow has no version to run")

    version = WorkflowVersionRepo(db).get(actor.tenant_id, version_id)
    if version is None or version.workflow_id != workflow.id:
        raise NotFoundError("version not found")

    try:
        run = materialize_run(
            db,
            tenant_id=actor.tenant_id,
            workflow_id=workflow.id,
            version=version,
            trigger="api" if actor.kind == "api_key" else "manual",
            created_by=str(actor.api_key_id or actor.user_id),
            idempotency_key=idempotency_key,
        )
        db.flush()
    except IntegrityError:
        # a concurrent trigger with the same key won the unique constraint race;
        # roll back and return the run it created
        db.rollback()
        if idempotency_key is not None:
            existing = runs.get_by_idempotency_key(actor.tenant_id, idempotency_key)
            if existing is not None:
                response.status_code = status.HTTP_200_OK
                return RunResponse.model_validate(existing)
        raise
    return RunResponse.model_validate(run)


@router.get("/runs", response_model=RunListResponse)
def list_runs(
    actor: Actor = Depends(get_actor),
    page: PageParams = Depends(get_page_params),
    db: Session = Depends(get_db),
) -> RunListResponse:
    runs, next_cursor = RunRepo(db).page(actor.tenant_id, cursor=page.cursor, limit=page.limit)
    return RunListResponse(
        data=[RunResponse.model_validate(r) for r in runs], next_cursor=next_cursor
    )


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


@router.post("/runs/{run_id}/cancel", response_model=RunResponse)
def cancel_run(
    run_id: uuid.UUID,
    actor: Actor = Depends(get_actor),
    db: Session = Depends(get_db),
) -> RunResponse:
    run = RunRepo(db).get(actor.tenant_id, run_id)
    if run is None:
        raise NotFoundError("run not found")
    if RunState(run.state) in RUN_TERMINAL:
        raise ConflictError("run is already finished")
    request_cancel(db, run)
    return RunResponse.model_validate(run)


@router.get("/runs/{run_id}/tasks", response_model=TaskListResponse)
def list_run_tasks(
    run_id: uuid.UUID,
    actor: Actor = Depends(get_actor),
    page: PageParams = Depends(get_page_params),
    db: Session = Depends(get_db),
) -> TaskListResponse:
    run = RunRepo(db).get(actor.tenant_id, run_id)
    if run is None:
        raise NotFoundError("run not found")
    tasks, next_cursor = TaskRepo(db).page_for_run(
        actor.tenant_id, run.id, cursor=page.cursor, limit=page.limit
    )
    return TaskListResponse(
        data=[TaskResponse.model_validate(t) for t in tasks], next_cursor=next_cursor
    )


@router.get("/runs/{run_id}/audit", response_model=AuditListResponse)
def run_audit(
    run_id: uuid.UUID,
    actor: Actor = Depends(get_actor),
    page: PageParams = Depends(get_page_params),
    db: Session = Depends(get_db),
) -> AuditListResponse:
    run = RunRepo(db).get(actor.tenant_id, run_id)
    if run is None:
        raise NotFoundError("run not found")
    attempts, next_cursor = AttemptRepo(db).page_for_run(
        actor.tenant_id, run.id, cursor=page.cursor, limit=page.limit
    )
    return AuditListResponse(
        data=[AttemptResponse.model_validate(a) for a in attempts], next_cursor=next_cursor
    )
