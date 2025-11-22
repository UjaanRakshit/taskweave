"""Pydantic request and response models for the API boundary."""

from __future__ import annotations

import datetime
import uuid
from typing import Any

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class SignupRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    tenant_id: uuid.UUID
    email: str
    created_at: datetime.datetime


class MeResponse(BaseModel):
    tenant_id: uuid.UUID
    kind: str
    user_id: uuid.UUID | None = None
    api_key_id: uuid.UUID | None = None


class ApiKeyCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=200)


class ApiKeyResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    prefix: str
    created_at: datetime.datetime
    last_used_at: datetime.datetime | None = None
    revoked_at: datetime.datetime | None = None


class ApiKeyCreateResponse(ApiKeyResponse):
    secret: str


class ApiKeyListResponse(BaseModel):
    data: list[ApiKeyResponse]
    next_cursor: str | None = None


class WorkflowCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=200)


class WorkflowUpdateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=200)


class WorkflowResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    tenant_id: uuid.UUID
    name: str
    current_version_id: uuid.UUID | None = None
    created_at: datetime.datetime
    updated_at: datetime.datetime


class WorkflowListResponse(BaseModel):
    data: list[WorkflowResponse]
    next_cursor: str | None = None


class WorkflowVersionCreateRequest(BaseModel):
    graph: dict[str, Any]


class WorkflowVersionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workflow_id: uuid.UUID
    version_no: int
    graph: dict[str, Any]
    created_at: datetime.datetime


class WorkflowVersionListResponse(BaseModel):
    data: list[WorkflowVersionResponse]
    next_cursor: str | None = None


class RunTriggerRequest(BaseModel):
    version_id: uuid.UUID | None = None


class RunResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    tenant_id: uuid.UUID
    workflow_id: uuid.UUID
    version_id: uuid.UUID
    state: str
    trigger: str
    created_at: datetime.datetime
    started_at: datetime.datetime | None = None
    finished_at: datetime.datetime | None = None


class RunListResponse(BaseModel):
    data: list[RunResponse]
    next_cursor: str | None = None


class TaskResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    run_id: uuid.UUID
    node_key: str
    type: str
    state: str
    output: dict[str, Any] | None = None
    attempts_count: int
    created_at: datetime.datetime
    updated_at: datetime.datetime


class TaskListResponse(BaseModel):
    data: list[TaskResponse]
    next_cursor: str | None = None


class AttemptResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    task_id: uuid.UUID
    run_id: uuid.UUID
    attempt_no: int
    state: str
    worker_id: str | None = None
    started_at: datetime.datetime | None = None
    finished_at: datetime.datetime | None = None
    error: dict[str, Any] | None = None
    created_at: datetime.datetime


class AuditListResponse(BaseModel):
    data: list[AttemptResponse]
    next_cursor: str | None = None


class ScheduleCreateRequest(BaseModel):
    cron: str = Field(min_length=1, max_length=200)
    timezone: str = Field(default="UTC", max_length=80)


class ScheduleUpdateRequest(BaseModel):
    cron: str | None = Field(default=None, max_length=200)
    timezone: str | None = Field(default=None, max_length=80)
    enabled: bool | None = None


class ScheduleResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    tenant_id: uuid.UUID
    workflow_id: uuid.UUID
    cron: str
    timezone: str
    enabled: bool
    last_fired_at: datetime.datetime | None = None
    next_fire_at: datetime.datetime | None = None
    created_at: datetime.datetime
    updated_at: datetime.datetime


class ScheduleListResponse(BaseModel):
    data: list[ScheduleResponse]
    next_cursor: str | None = None
