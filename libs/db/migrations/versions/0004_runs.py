"""runs, tasks, task_dependencies, attempts

Revision ID: 0004_runs
Revises: 0003_workflows
Create Date: 2026-05-31
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004_runs"
down_revision: str | None = "0003_workflows"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _uuid() -> postgresql.UUID:
    return postgresql.UUID(as_uuid=True)


def upgrade() -> None:
    op.create_table(
        "runs",
        sa.Column("id", _uuid(), primary_key=True),
        sa.Column("tenant_id", _uuid(), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("workflow_id", _uuid(), sa.ForeignKey("workflows.id"), nullable=False),
        sa.Column("version_id", _uuid(), sa.ForeignKey("workflow_versions.id"), nullable=False),
        sa.Column("state", sa.String(), nullable=False),
        sa.Column("trigger", sa.String(), nullable=False),
        sa.Column("idempotency_key", sa.String(), nullable=True),
        sa.Column("created_by", sa.String(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("tenant_id", "idempotency_key", name="uq_run_idempotency"),
    )
    op.create_index("ix_runs_tenant_id", "runs", ["tenant_id"])
    op.create_index("ix_runs_workflow_id", "runs", ["workflow_id"])

    op.create_table(
        "tasks",
        sa.Column("id", _uuid(), primary_key=True),
        sa.Column("tenant_id", _uuid(), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("run_id", _uuid(), sa.ForeignKey("runs.id"), nullable=False),
        sa.Column("node_key", sa.String(), nullable=False),
        sa.Column("type", sa.String(), nullable=False),
        sa.Column("state", sa.String(), nullable=False),
        sa.Column("config", postgresql.JSONB(), nullable=False),
        sa.Column("output", postgresql.JSONB(), nullable=True),
        sa.Column("attempts_count", sa.Integer(), nullable=False),
        sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("backoff_strategy", sa.String(), nullable=False, server_default="exponential"),
        sa.Column("backoff_base_ms", sa.Integer(), nullable=False, server_default="1000"),
        sa.Column("backoff_max_ms", sa.Integer(), nullable=False, server_default="60000"),
        sa.Column("timeout_ms", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_tasks_tenant_id", "tasks", ["tenant_id"])
    op.create_index("ix_tasks_run_id", "tasks", ["run_id"])

    op.create_table(
        "task_dependencies",
        sa.Column("id", _uuid(), primary_key=True),
        sa.Column("tenant_id", _uuid(), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("run_id", _uuid(), sa.ForeignKey("runs.id"), nullable=False),
        sa.Column("from_task_id", _uuid(), sa.ForeignKey("tasks.id"), nullable=False),
        sa.Column("to_task_id", _uuid(), sa.ForeignKey("tasks.id"), nullable=False),
        sa.Column("condition", sa.String(), nullable=True),
        sa.Column("continue_on_failure", sa.Boolean(), nullable=False),
        sa.Column("resolution", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_task_dependencies_tenant_id", "task_dependencies", ["tenant_id"])
    op.create_index("ix_task_dependencies_run_id", "task_dependencies", ["run_id"])
    op.create_index("ix_task_dependencies_from", "task_dependencies", ["from_task_id"])
    op.create_index("ix_task_dependencies_to", "task_dependencies", ["to_task_id"])

    op.create_table(
        "attempts",
        sa.Column("id", _uuid(), primary_key=True),
        sa.Column("tenant_id", _uuid(), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("task_id", _uuid(), sa.ForeignKey("tasks.id"), nullable=False),
        sa.Column("run_id", _uuid(), sa.ForeignKey("runs.id"), nullable=False),
        sa.Column("attempt_no", sa.Integer(), nullable=False),
        sa.Column("state", sa.String(), nullable=False),
        sa.Column("worker_id", sa.String(), nullable=True),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("heartbeat_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("scheduled_for", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error", postgresql.JSONB(), nullable=True),
        sa.Column("idempotency_key", sa.String(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_attempts_tenant_id", "attempts", ["tenant_id"])
    op.create_index("ix_attempts_task_id", "attempts", ["task_id"])
    op.create_index("ix_attempts_run_id", "attempts", ["run_id"])
    # the claim query's hot path
    op.create_index("ix_attempts_claim", "attempts", ["state", "scheduled_for"])
    # the reaper's sweep (M4)
    op.create_index("ix_attempts_lease", "attempts", ["lease_expires_at"])


def downgrade() -> None:
    op.drop_table("attempts")
    op.drop_table("task_dependencies")
    op.drop_table("tasks")
    op.drop_table("runs")
