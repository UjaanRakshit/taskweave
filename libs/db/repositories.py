"""Repositories for the identity tables.

Most queries are tenant-scoped through TenantRepository. The exceptions are the
auth bootstrap lookups (by email, by api-key prefix, by session token): those run
before a tenant is known and are what establish it, so they query globally on
purpose. Everything downstream of auth is tenant-scoped.
"""

from __future__ import annotations

import datetime
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from db.models import ApiKey, Tenant, User
from db.models import Session as SessionModel
from db.repository import TenantRepository


def _utcnow() -> datetime.datetime:
    return datetime.datetime.now(datetime.UTC)


class TenantRepo:
    def __init__(self, session: Session) -> None:
        self.session = session

    def create(self) -> Tenant:
        tenant = Tenant()
        self.session.add(tenant)
        self.session.flush()
        return tenant


class UserRepo:
    def __init__(self, session: Session) -> None:
        self.session = session

    def create(self, tenant_id: uuid.UUID, email: str, password_hash: str) -> User:
        user = User(tenant_id=tenant_id, email=email, password_hash=password_hash)
        self.session.add(user)
        self.session.flush()
        return user

    def get_by_email(self, email: str) -> User | None:
        # auth bootstrap: email is globally unique, used before tenant is known
        return self.session.execute(select(User).where(User.email == email)).scalar_one_or_none()

    def get(self, tenant_id: uuid.UUID, user_id: uuid.UUID) -> User | None:
        stmt = select(User).where(User.tenant_id == tenant_id, User.id == user_id)
        return self.session.execute(stmt).scalar_one_or_none()


class ApiKeyRepo(TenantRepository[ApiKey]):
    model = ApiKey

    def create(self, tenant_id: uuid.UUID, name: str, prefix: str, key_hash: str) -> ApiKey:
        key = ApiKey(tenant_id=tenant_id, name=name, prefix=prefix, key_hash=key_hash)
        self.session.add(key)
        self.session.flush()
        return key

    def get_by_prefix(self, prefix: str) -> list[ApiKey]:
        # auth bootstrap: prefix lookup before tenant is known
        return list(self.session.execute(select(ApiKey).where(ApiKey.prefix == prefix)).scalars())

    def revoke(self, key: ApiKey) -> None:
        key.revoked_at = _utcnow()
        self.session.flush()

    def touch(self, key: ApiKey) -> None:
        key.last_used_at = _utcnow()
        self.session.flush()


class SessionRepo:
    def __init__(self, session: Session) -> None:
        self.session = session

    def create(
        self,
        tenant_id: uuid.UUID,
        user_id: uuid.UUID,
        token_hash: str,
        expires_at: datetime.datetime,
    ) -> SessionModel:
        row = SessionModel(
            tenant_id=tenant_id, user_id=user_id, token_hash=token_hash, expires_at=expires_at
        )
        self.session.add(row)
        self.session.flush()
        return row

    def get_by_token_hash(self, token_hash: str) -> SessionModel | None:
        stmt = select(SessionModel).where(SessionModel.token_hash == token_hash)
        return self.session.execute(stmt).scalar_one_or_none()

    def delete_by_token_hash(self, token_hash: str) -> None:
        row = self.get_by_token_hash(token_hash)
        if row is not None:
            self.session.delete(row)
            self.session.flush()
