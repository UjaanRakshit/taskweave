"""Cron parsing and next-fire unit tests."""

from __future__ import annotations

import datetime

from core.cron import is_valid_cron, next_fire


def test_valid_expressions() -> None:
    assert is_valid_cron("*/5 * * * *")
    assert is_valid_cron("0 0 * * *")


def test_invalid_expressions() -> None:
    assert not is_valid_cron("not a cron")
    assert not is_valid_cron("99 99 * * *")


def test_next_fire_advances_to_expected_instant() -> None:
    after = datetime.datetime(2026, 5, 31, 12, 0, tzinfo=datetime.UTC)
    assert next_fire("0 0 * * *", after) == datetime.datetime(
        2026, 6, 1, 0, 0, tzinfo=datetime.UTC
    )


def test_next_fire_is_strictly_future_and_utc_aware() -> None:
    after = datetime.datetime(2026, 5, 31, 12, 0, tzinfo=datetime.UTC)
    nxt = next_fire("*/5 * * * *", after)
    assert nxt > after
    assert nxt.tzinfo is not None
