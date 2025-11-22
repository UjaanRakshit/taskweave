"""Cron schedule CRUD, scoped to a workflow."""

from __future__ import annotations

import datetime
import uuid

from common.errors import NotFoundError, ValidationError
from core.cron import is_valid_cron, next_fire
from db.repositories import ScheduleRepo, WorkflowRepo
from db.session import get_db
from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from api.deps import Actor, PageParams, get_actor, get_page_params
from api.schemas import (
    ScheduleCreateRequest,
    ScheduleListResponse,
    ScheduleResponse,
    ScheduleUpdateRequest,
)

router = APIRouter(prefix="/api/v1", tags=["schedules"])


def _utcnow() -> datetime.datetime:
    return datetime.datetime.now(datetime.UTC)


@router.post(
    "/workflows/{workflow_id}/schedules",
    response_model=ScheduleResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_schedule(
    workflow_id: uuid.UUID,
    body: ScheduleCreateRequest,
    actor: Actor = Depends(get_actor),
    db: Session = Depends(get_db),
) -> ScheduleResponse:
    workflow = WorkflowRepo(db).get(actor.tenant_id, workflow_id)
    if workflow is None:
        raise NotFoundError("workflow not found")
    if not is_valid_cron(body.cron):
        raise ValidationError(
            "invalid cron expression",
            details=[{"field": "cron", "issue": "not a valid cron expression"}],
        )
    nxt = next_fire(body.cron, _utcnow())
    sched = ScheduleRepo(db).create(actor.tenant_id, workflow.id, body.cron, body.timezone, nxt)
    return ScheduleResponse.model_validate(sched)


@router.get("/workflows/{workflow_id}/schedules", response_model=ScheduleListResponse)
def list_schedules(
    workflow_id: uuid.UUID,
    actor: Actor = Depends(get_actor),
    page: PageParams = Depends(get_page_params),
    db: Session = Depends(get_db),
) -> ScheduleListResponse:
    workflow = WorkflowRepo(db).get(actor.tenant_id, workflow_id)
    if workflow is None:
        raise NotFoundError("workflow not found")
    rows, next_cursor = ScheduleRepo(db).page_for_workflow(
        actor.tenant_id, workflow.id, cursor=page.cursor, limit=page.limit
    )
    return ScheduleListResponse(
        data=[ScheduleResponse.model_validate(s) for s in rows], next_cursor=next_cursor
    )


@router.patch("/schedules/{schedule_id}", response_model=ScheduleResponse)
def update_schedule(
    schedule_id: uuid.UUID,
    body: ScheduleUpdateRequest,
    actor: Actor = Depends(get_actor),
    db: Session = Depends(get_db),
) -> ScheduleResponse:
    repo = ScheduleRepo(db)
    sched = repo.get(actor.tenant_id, schedule_id)
    if sched is None:
        raise NotFoundError("schedule not found")
    if body.cron is not None:
        if not is_valid_cron(body.cron):
            raise ValidationError(
                "invalid cron expression",
                details=[{"field": "cron", "issue": "not a valid cron expression"}],
            )
        sched.cron = body.cron
        sched.next_fire_at = next_fire(body.cron, _utcnow())
    if body.timezone is not None:
        sched.timezone = body.timezone
    if body.enabled is not None:
        sched.enabled = body.enabled
    db.flush()
    return ScheduleResponse.model_validate(sched)


@router.delete("/schedules/{schedule_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_schedule(
    schedule_id: uuid.UUID,
    actor: Actor = Depends(get_actor),
    db: Session = Depends(get_db),
) -> Response:
    repo = ScheduleRepo(db)
    sched = repo.get(actor.tenant_id, schedule_id)
    if sched is None:
        raise NotFoundError("schedule not found")
    repo.delete(sched)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
