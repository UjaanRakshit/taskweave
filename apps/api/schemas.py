"""Pydantic request and response models for the API boundary."""

from __future__ import annotations

import datetime
import uuid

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
