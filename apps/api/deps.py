"""The unified auth dependency.

One dependency resolves the actor (a user via session cookie, or an api key via
Authorization: Bearer) and the tenant. Endpoints depend on this and never parse
auth headers themselves. Every actor carries a tenant_id, which is what the
repository layer scopes by.
"""

from __future__ import annotations

import datetime
import secrets
import uuid
from dataclasses import dataclass

from common.config import get_settings
from common.errors import TooManyRequestsError, UnauthorizedError
from common.metrics import record_auth, record_rate_limit_hit
from common.ratelimit import check_rate_limit
from common.security import API_KEY_PREFIX_LEN, sha256_hex
from db.pagination import clamp_limit
from db.repositories import ApiKeyRepo, SessionRepo
from db.session import get_db
from fastapi import Depends, Query, Request
from sqlalchemy.orm import Session


@dataclass
class Actor:
    tenant_id: uuid.UUID
    kind: str  # "user" or "api_key"
    user_id: uuid.UUID | None = None
    api_key_id: uuid.UUID | None = None


@dataclass
class PageParams:
    cursor: str | None
    limit: int


def get_page_params(
    cursor: str | None = Query(default=None),
    limit: int | None = Query(default=None, ge=1, le=200),
) -> PageParams:
    return PageParams(cursor=cursor, limit=clamp_limit(limit))


def _resolve_api_key(db: Session, raw: str) -> Actor:
    repo = ApiKeyRepo(db)
    prefix = raw[:API_KEY_PREFIX_LEN]
    key_hash = sha256_hex(raw)
    for key in repo.get_by_prefix(prefix):
        if secrets.compare_digest(key.key_hash, key_hash):
            if key.revoked_at is not None:
                record_auth("api_key", "failure")
                raise UnauthorizedError("api key has been revoked")
            repo.touch(key)
            record_auth("api_key", "success")
            return Actor(tenant_id=key.tenant_id, kind="api_key", api_key_id=key.id)
    record_auth("api_key", "failure")
    raise UnauthorizedError("invalid api key")


def _resolve_session(db: Session, token: str) -> Actor:
    row = SessionRepo(db).get_by_token_hash(sha256_hex(token))
    if row is None:
        record_auth("session", "failure")
        raise UnauthorizedError("invalid session")
    if row.expires_at < datetime.datetime.now(datetime.UTC):
        record_auth("session", "failure")
        raise UnauthorizedError("session expired")
    record_auth("session", "success")
    return Actor(tenant_id=row.tenant_id, kind="user", user_id=row.user_id)


def _enforce_rate_limit(actor: Actor) -> None:
    """Token-bucket limit per api key and per tenant. Fails open (Redis down)."""
    settings = get_settings()
    if not settings.rate_limit_enabled:
        return
    window = settings.rate_limit_window_seconds
    if actor.api_key_id is not None:
        res = check_rate_limit(
            f"rl:key:{actor.api_key_id}",
            limit=settings.rate_limit_per_api_key,
            window_seconds=window,
        )
        if not res.allowed:
            record_rate_limit_hit("api_key")
            raise TooManyRequestsError(
                "rate limit exceeded", headers={"Retry-After": str(res.retry_after)}
            )
    res = check_rate_limit(
        f"rl:tenant:{actor.tenant_id}",
        limit=settings.rate_limit_per_tenant,
        window_seconds=window,
    )
    if not res.allowed:
        record_rate_limit_hit("tenant")
        raise TooManyRequestsError(
            "rate limit exceeded", headers={"Retry-After": str(res.retry_after)}
        )


def get_actor(request: Request, db: Session = Depends(get_db)) -> Actor:
    auth = request.headers.get("Authorization")
    if auth and auth.startswith("Bearer "):
        actor = _resolve_api_key(db, auth[len("Bearer ") :])
    else:
        cookie = request.cookies.get(get_settings().session_cookie_name)
        if not cookie:
            raise UnauthorizedError("authentication required")
        actor = _resolve_session(db, cookie)

    _enforce_rate_limit(actor)
    return actor
