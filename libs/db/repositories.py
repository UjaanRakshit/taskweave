"""Repositories for identity (M1), workflows (M2), runs (M3), schedules (M5).

Most queries are tenant-scoped through TenantRepository. The exceptions are the
auth bootstrap lookups (by email, by api-key prefix, by session token): those run
before a tenant is known and are what establish it, so they query globally on
purpose. Everything downstream of auth is tenant-scoped.
"""

from __future__ import annotations

import datetime
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from db.models import ApiKey, Attempt, Run, Schedule, Task, Tenant, User, Workflow, WorkflowVersion
from db.models import Session as SessionModel
from db.pagination import paginate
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
        rows = self.session.execute(select(ApiKey).where(ApiKey.prefix == prefix)).scalars().all()
        return list(rows)

    def revoke(self, key: ApiKey) -> None:
        key.revoked_at = _utcnow()
        self.session.flush()

    def touch(self, key: ApiKey) -> None:
        key.last_used_at = _utcnow()
        self.session.flush()

    def page(
        self, tenant_id: uuid.UUID, *, cursor: str | None, limit: int
    ) -> tuple[list[ApiKey], str | None]:
        stmt = select(ApiKey).where(ApiKey.tenant_id == tenant_id)
        return paginate(self.session, stmt, ApiKey, cursor=cursor, limit=limit)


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


class WorkflowRepo(TenantRepository[Workflow]):
    model = Workflow

    def create(self, tenant_id: uuid.UUID, name: str) -> Workflow:
        wf = Workflow(tenant_id=tenant_id, name=name)
        self.session.add(wf)
        self.session.flush()
        return wf

    def rename(self, wf: Workflow, name: str) -> Workflow:
        wf.name = name
        self.session.flush()
        return wf

    def set_current_version(self, wf: Workflow, version_id: uuid.UUID) -> None:
        wf.current_version_id = version_id
        self.session.flush()

    def delete(self, wf: Workflow) -> None:
        self.session.delete(wf)
        self.session.flush()

    def page(
        self, tenant_id: uuid.UUID, *, cursor: str | None, limit: int
    ) -> tuple[list[Workflow], str | None]:
        stmt = select(Workflow).where(Workflow.tenant_id == tenant_id)
        return paginate(self.session, stmt, Workflow, cursor=cursor, limit=limit)


class WorkflowVersionRepo(TenantRepository[WorkflowVersion]):
    model = WorkflowVersion

    def next_version_no(self, workflow_id: uuid.UUID) -> int:
        stmt = select(func.max(WorkflowVersion.version_no)).where(
            WorkflowVersion.workflow_id == workflow_id
        )
        current = self.session.execute(stmt).scalar()
        return (current or 0) + 1

    def create(
        self,
        tenant_id: uuid.UUID,
        workflow_id: uuid.UUID,
        version_no: int,
        graph: dict[str, object],
    ) -> WorkflowVersion:
        version = WorkflowVersion(
            tenant_id=tenant_id, workflow_id=workflow_id, version_no=version_no, graph=graph
        )
        self.session.add(version)
        self.session.flush()
        return version

    def list_for_workflow(
        self, tenant_id: uuid.UUID, workflow_id: uuid.UUID
    ) -> list[WorkflowVersion]:
        stmt = (
            select(WorkflowVersion)
            .where(
                WorkflowVersion.tenant_id == tenant_id,
                WorkflowVersion.workflow_id == workflow_id,
            )
            .order_by(WorkflowVersion.version_no)
        )
        return list(self.session.execute(stmt).scalars().all())

    def page_for_workflow(
        self, tenant_id: uuid.UUID, workflow_id: uuid.UUID, *, cursor: str | None, limit: int
    ) -> tuple[list[WorkflowVersion], str | None]:
        stmt = select(WorkflowVersion).where(
            WorkflowVersion.tenant_id == tenant_id,
            WorkflowVersion.workflow_id == workflow_id,
        )
        return paginate(self.session, stmt, WorkflowVersion, cursor=cursor, limit=limit)


class RunRepo(TenantRepository[Run]):
    model = Run

    def list_recent(self, tenant_id: uuid.UUID, *, limit: int = 50) -> list[Run]:
        stmt = (
            select(Run)
            .where(Run.tenant_id == tenant_id)
            .order_by(Run.created_at.desc())
            .limit(limit)
        )
        return list(self.session.execute(stmt).scalars().all())

    def get_by_idempotency_key(self, tenant_id: uuid.UUID, key: str) -> Run | None:
        stmt = select(Run).where(Run.tenant_id == tenant_id, Run.idempotency_key == key)
        return self.session.execute(stmt).scalar_one_or_none()

    def page(
        self, tenant_id: uuid.UUID, *, cursor: str | None, limit: int
    ) -> tuple[list[Run], str | None]:
        # newest first: descending over the time-sortable UUIDv7 id
        stmt = select(Run).where(Run.tenant_id == tenant_id)
        return paginate(self.session, stmt, Run, cursor=cursor, limit=limit, descending=True)


class TaskRepo(TenantRepository[Task]):
    model = Task

    def list_for_run(self, tenant_id: uuid.UUID, run_id: uuid.UUID) -> list[Task]:
        stmt = (
            select(Task)
            .where(Task.tenant_id == tenant_id, Task.run_id == run_id)
            .order_by(Task.created_at)
        )
        return list(self.session.execute(stmt).scalars().all())

    def page_for_run(
        self, tenant_id: uuid.UUID, run_id: uuid.UUID, *, cursor: str | None, limit: int
    ) -> tuple[list[Task], str | None]:
        stmt = select(Task).where(Task.tenant_id == tenant_id, Task.run_id == run_id)
        return paginate(self.session, stmt, Task, cursor=cursor, limit=limit)


class AttemptRepo(TenantRepository[Attempt]):
    model = Attempt

    def page_for_run(
        self, tenant_id: uuid.UUID, run_id: uuid.UUID, *, cursor: str | None, limit: int
    ) -> tuple[list[Attempt], str | None]:
        # the audit log: every execution attempt of a run, oldest first
        stmt = select(Attempt).where(Attempt.tenant_id == tenant_id, Attempt.run_id == run_id)
        return paginate(self.session, stmt, Attempt, cursor=cursor, limit=limit)


class ScheduleRepo(TenantRepository[Schedule]):
    model = Schedule

    def create(
        self,
        tenant_id: uuid.UUID,
        workflow_id: uuid.UUID,
        cron: str,
        timezone: str,
        next_fire_at: datetime.datetime,
    ) -> Schedule:
        sched = Schedule(
            tenant_id=tenant_id,
            workflow_id=workflow_id,
            cron=cron,
            timezone=timezone,
            next_fire_at=next_fire_at,
        )
        self.session.add(sched)
        self.session.flush()
        return sched

    def list_for_workflow(self, tenant_id: uuid.UUID, workflow_id: uuid.UUID) -> list[Schedule]:
        stmt = (
            select(Schedule)
            .where(Schedule.tenant_id == tenant_id, Schedule.workflow_id == workflow_id)
            .order_by(Schedule.created_at)
        )
        return list(self.session.execute(stmt).scalars().all())

    def page_for_workflow(
        self, tenant_id: uuid.UUID, workflow_id: uuid.UUID, *, cursor: str | None, limit: int
    ) -> tuple[list[Schedule], str | None]:
        stmt = select(Schedule).where(
            Schedule.tenant_id == tenant_id, Schedule.workflow_id == workflow_id
        )
        return paginate(self.session, stmt, Schedule, cursor=cursor, limit=limit)

    def delete(self, sched: Schedule) -> None:
        self.session.delete(sched)
        self.session.flush()
