"""Cursor pagination over UUIDv7-keyed tables.

Primary keys are UUIDv7, which sort by creation time, so the id itself is a
stable opaque cursor: every list orders by id and a page's cursor is the last
id returned. We fetch one extra row to know whether a next page exists without a
second count query. Ascending = chronological; descending = newest first.
"""

from __future__ import annotations

import uuid

from common.errors import ValidationError
from sqlalchemy import Select
from sqlalchemy.orm import Session

from db.base import Base

DEFAULT_PAGE_SIZE = 50
MAX_PAGE_SIZE = 200


def clamp_limit(limit: int | None) -> int:
    if limit is None or limit < 1:
        return DEFAULT_PAGE_SIZE
    return min(limit, MAX_PAGE_SIZE)


def paginate[ModelT: Base](
    session: Session,
    stmt: Select[tuple[ModelT]],
    model: type[ModelT],
    *,
    cursor: str | None,
    limit: int,
    descending: bool = False,
) -> tuple[list[ModelT], str | None]:
    """Apply a cursor + order + limit to stmt; return (rows, next_cursor)."""
    id_col = model.id  # type: ignore[attr-defined]
    if cursor:
        try:
            cid = uuid.UUID(cursor)
        except ValueError as exc:
            raise ValidationError(
                "invalid cursor",
                details=[{"field": "cursor", "issue": "not a valid cursor"}],
            ) from exc
        stmt = stmt.where(id_col < cid if descending else id_col > cid)
    stmt = stmt.order_by(id_col.desc() if descending else id_col.asc()).limit(limit + 1)
    rows = list(session.execute(stmt).scalars())
    next_cursor = None
    if len(rows) > limit:
        rows = rows[:limit]
        next_cursor = str(rows[-1].id)  # type: ignore[attr-defined]
    return rows, next_cursor
