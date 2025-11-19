"""Cron schedule math, thin wrapper over croniter. Pure and UTC-based."""

from __future__ import annotations

import datetime

from croniter import croniter


def is_valid_cron(expr: str) -> bool:
    return bool(croniter.is_valid(expr))


def next_fire(expr: str, after: datetime.datetime) -> datetime.datetime:
    """Return the next fire time strictly after `after` (tz-aware in/out)."""
    nxt: datetime.datetime = croniter(expr, after).get_next(datetime.datetime)
    if nxt.tzinfo is None:
        nxt = nxt.replace(tzinfo=datetime.UTC)
    return nxt
