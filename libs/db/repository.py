"""Tenant-scoped repository base.

Hard rule from the conventions: no query against a tenant-scoped table runs
without a tenant_id filter. Every read here takes tenant_id as a required
argument so a caller physically cannot forget it. Concrete repositories for the
real tables build on this base in later milestones.
"""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from db.base import Base


class TenantRepository[ModelT: Base]:
    """Base repository whose every scoped query is filtered by tenant_id."""

    model: type[ModelT]

    def __init__(self, session: Session) -> None:
        self.session = session

    def get(self, tenant_id: uuid.UUID, entity_id: uuid.UUID) -> ModelT | None:
        stmt = select(self.model).where(
            self.model.tenant_id == tenant_id,  # type: ignore[attr-defined]
            self.model.id == entity_id,  # type: ignore[attr-defined]
        )
        return self.session.execute(stmt).scalar_one_or_none()

    def list(self, tenant_id: uuid.UUID, *, limit: int = 50) -> list[ModelT]:
        stmt = (
            select(self.model)
            .where(self.model.tenant_id == tenant_id)  # type: ignore[attr-defined]
            .limit(limit)
        )
        return list(self.session.execute(stmt).scalars().all())

    def add(self, entity: ModelT) -> ModelT:
        self.session.add(entity)
        self.session.flush()
        return entity
