"""API key management: create (secret shown once), list, revoke."""

from __future__ import annotations

import uuid

from common.errors import NotFoundError
from common.security import generate_api_key
from db.repositories import ApiKeyRepo
from db.session import get_db
from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from api.deps import Actor, PageParams, get_actor, get_page_params
from api.schemas import (
    ApiKeyCreateRequest,
    ApiKeyCreateResponse,
    ApiKeyListResponse,
    ApiKeyResponse,
)

router = APIRouter(prefix="/api/v1/api-keys", tags=["api-keys"])


@router.post("", response_model=ApiKeyCreateResponse, status_code=status.HTTP_201_CREATED)
def create_api_key(
    body: ApiKeyCreateRequest,
    actor: Actor = Depends(get_actor),
    db: Session = Depends(get_db),
) -> ApiKeyCreateResponse:
    raw, prefix, key_hash = generate_api_key()
    key = ApiKeyRepo(db).create(actor.tenant_id, body.name, prefix, key_hash)
    base = ApiKeyResponse.model_validate(key).model_dump()
    return ApiKeyCreateResponse(**base, secret=raw)


@router.get("", response_model=ApiKeyListResponse)
def list_api_keys(
    actor: Actor = Depends(get_actor),
    page: PageParams = Depends(get_page_params),
    db: Session = Depends(get_db),
) -> ApiKeyListResponse:
    keys, next_cursor = ApiKeyRepo(db).page(actor.tenant_id, cursor=page.cursor, limit=page.limit)
    return ApiKeyListResponse(
        data=[ApiKeyResponse.model_validate(k) for k in keys], next_cursor=next_cursor
    )


@router.delete("/{key_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_api_key(
    key_id: uuid.UUID,
    actor: Actor = Depends(get_actor),
    db: Session = Depends(get_db),
) -> Response:
    repo = ApiKeyRepo(db)
    key = repo.get(actor.tenant_id, key_id)
    if key is None:
        raise NotFoundError("api key not found")
    repo.revoke(key)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
