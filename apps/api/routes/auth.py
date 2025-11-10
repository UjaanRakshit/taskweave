"""Auth endpoints: signup, login, logout, me."""

from __future__ import annotations

import datetime

from common.config import get_settings
from common.errors import ConflictError, UnauthorizedError
from common.metrics import record_auth
from common.security import (
    generate_session_token,
    hash_password,
    sha256_hex,
    verify_password,
)
from db.repositories import SessionRepo, TenantRepo, UserRepo
from db.session import get_db
from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.orm import Session

from api.deps import Actor, get_actor
from api.schemas import LoginRequest, MeResponse, SignupRequest, UserResponse

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


def _set_session_cookie(response: Response, token: str) -> None:
    settings = get_settings()
    response.set_cookie(
        key=settings.session_cookie_name,
        value=token,
        max_age=settings.session_ttl_seconds,
        httponly=True,
        secure=settings.is_prod,
        samesite="lax",
    )


@router.post("/signup", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def signup(body: SignupRequest, db: Session = Depends(get_db)) -> UserResponse:
    users = UserRepo(db)
    if users.get_by_email(body.email) is not None:
        raise ConflictError("email already registered")
    tenant = TenantRepo(db).create()
    user = users.create(tenant.id, body.email, hash_password(body.password))
    return UserResponse.model_validate(user)


@router.post("/login", response_model=UserResponse)
def login(body: LoginRequest, response: Response, db: Session = Depends(get_db)) -> UserResponse:
    user = UserRepo(db).get_by_email(body.email)
    if user is None or not verify_password(user.password_hash, body.password):
        record_auth("session", "failure")
        raise UnauthorizedError("invalid credentials")

    settings = get_settings()
    token = generate_session_token()
    expires_at = datetime.datetime.now(datetime.UTC) + datetime.timedelta(
        seconds=settings.session_ttl_seconds
    )
    SessionRepo(db).create(user.tenant_id, user.id, sha256_hex(token), expires_at)
    _set_session_cookie(response, token)
    record_auth("session", "success")
    return UserResponse.model_validate(user)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(request: Request, db: Session = Depends(get_db)) -> Response:
    settings = get_settings()
    token = request.cookies.get(settings.session_cookie_name)
    if token:
        # delete the durable session row so the token cannot be reused
        SessionRepo(db).delete_by_token_hash(sha256_hex(token))
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    response.delete_cookie(settings.session_cookie_name)
    return response


@router.get("/me", response_model=MeResponse)
def me(actor: Actor = Depends(get_actor)) -> MeResponse:
    return MeResponse(
        tenant_id=actor.tenant_id,
        kind=actor.kind,
        user_id=actor.user_id,
        api_key_id=actor.api_key_id,
    )
