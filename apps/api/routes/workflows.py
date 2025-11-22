"""Workflow CRUD and version minting with graph validation."""

from __future__ import annotations

import uuid

from common.errors import NotFoundError, ValidationError
from core.graph import validate_graph
from db.models import Workflow
from db.repositories import WorkflowRepo, WorkflowVersionRepo
from db.session import get_db
from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from api.deps import Actor, PageParams, get_actor, get_page_params
from api.schemas import (
    WorkflowCreateRequest,
    WorkflowListResponse,
    WorkflowResponse,
    WorkflowUpdateRequest,
    WorkflowVersionCreateRequest,
    WorkflowVersionListResponse,
    WorkflowVersionResponse,
)

router = APIRouter(prefix="/api/v1/workflows", tags=["workflows"])


def _load_workflow(repo: WorkflowRepo, tenant_id: uuid.UUID, workflow_id: uuid.UUID) -> Workflow:
    wf = repo.get(tenant_id, workflow_id)
    if wf is None:
        raise NotFoundError("workflow not found")
    return wf


@router.post("", response_model=WorkflowResponse, status_code=status.HTTP_201_CREATED)
def create_workflow(
    body: WorkflowCreateRequest,
    actor: Actor = Depends(get_actor),
    db: Session = Depends(get_db),
) -> WorkflowResponse:
    wf = WorkflowRepo(db).create(actor.tenant_id, body.name)
    return WorkflowResponse.model_validate(wf)


@router.get("", response_model=WorkflowListResponse)
def list_workflows(
    actor: Actor = Depends(get_actor),
    page: PageParams = Depends(get_page_params),
    db: Session = Depends(get_db),
) -> WorkflowListResponse:
    workflows, next_cursor = WorkflowRepo(db).page(
        actor.tenant_id, cursor=page.cursor, limit=page.limit
    )
    return WorkflowListResponse(
        data=[WorkflowResponse.model_validate(w) for w in workflows], next_cursor=next_cursor
    )


@router.get("/{workflow_id}", response_model=WorkflowResponse)
def get_workflow(
    workflow_id: uuid.UUID,
    actor: Actor = Depends(get_actor),
    db: Session = Depends(get_db),
) -> WorkflowResponse:
    wf = _load_workflow(WorkflowRepo(db), actor.tenant_id, workflow_id)
    return WorkflowResponse.model_validate(wf)


@router.patch("/{workflow_id}", response_model=WorkflowResponse)
def update_workflow(
    workflow_id: uuid.UUID,
    body: WorkflowUpdateRequest,
    actor: Actor = Depends(get_actor),
    db: Session = Depends(get_db),
) -> WorkflowResponse:
    repo = WorkflowRepo(db)
    wf = _load_workflow(repo, actor.tenant_id, workflow_id)
    repo.rename(wf, body.name)
    return WorkflowResponse.model_validate(wf)


@router.post(
    "/{workflow_id}/versions",
    response_model=WorkflowVersionResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_version(
    workflow_id: uuid.UUID,
    body: WorkflowVersionCreateRequest,
    actor: Actor = Depends(get_actor),
    db: Session = Depends(get_db),
) -> WorkflowVersionResponse:
    wf_repo = WorkflowRepo(db)
    wf = _load_workflow(wf_repo, actor.tenant_id, workflow_id)

    errors = validate_graph(body.graph)
    if errors:
        details = [{"code": e.code, "field": e.locator, "issue": e.message} for e in errors]
        raise ValidationError("graph validation failed", details=details)

    versions = WorkflowVersionRepo(db)
    version_no = versions.next_version_no(wf.id)
    version = versions.create(actor.tenant_id, wf.id, version_no, body.graph)
    wf_repo.set_current_version(wf, version.id)
    return WorkflowVersionResponse.model_validate(version)


@router.get("/{workflow_id}/versions", response_model=WorkflowVersionListResponse)
def list_versions(
    workflow_id: uuid.UUID,
    actor: Actor = Depends(get_actor),
    page: PageParams = Depends(get_page_params),
    db: Session = Depends(get_db),
) -> WorkflowVersionListResponse:
    wf = _load_workflow(WorkflowRepo(db), actor.tenant_id, workflow_id)
    versions, next_cursor = WorkflowVersionRepo(db).page_for_workflow(
        actor.tenant_id, wf.id, cursor=page.cursor, limit=page.limit
    )
    return WorkflowVersionListResponse(
        data=[WorkflowVersionResponse.model_validate(v) for v in versions], next_cursor=next_cursor
    )


@router.get("/{workflow_id}/versions/{version_id}", response_model=WorkflowVersionResponse)
def get_version(
    workflow_id: uuid.UUID,
    version_id: uuid.UUID,
    actor: Actor = Depends(get_actor),
    db: Session = Depends(get_db),
) -> WorkflowVersionResponse:
    _load_workflow(WorkflowRepo(db), actor.tenant_id, workflow_id)
    version = WorkflowVersionRepo(db).get(actor.tenant_id, version_id)
    if version is None or version.workflow_id != workflow_id:
        raise NotFoundError("version not found")
    return WorkflowVersionResponse.model_validate(version)
