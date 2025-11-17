"""durability: cancel_requested on runs

Revision ID: 0005_durability
Revises: 0004_runs
Create Date: 2026-05-31

The retry/backoff/timeout columns on tasks and the lease columns on attempts
already landed in 0004; M4 only needs a cooperative-cancellation flag on runs.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005_durability"
down_revision: str | None = "0004_runs"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "runs",
        sa.Column("cancel_requested", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade() -> None:
    op.drop_column("runs", "cancel_requested")
