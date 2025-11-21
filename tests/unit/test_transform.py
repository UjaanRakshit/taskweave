"""Transform / map fan-out unit tests."""

from __future__ import annotations

from core.transform import DEFAULT_FANOUT, HARD_CAP, effective_cap, map_items


def test_reads_list_from_source_path() -> None:
    items, err = map_items({"source": "up.rows"}, {"up": {"rows": [1, 2, 3]}})
    assert err is None
    assert items == [1, 2, 3]


def test_missing_source_is_error() -> None:
    items, err = map_items({}, {})
    assert items is None
    assert err is not None


def test_non_list_source_is_error() -> None:
    items, err = map_items({"source": "up.rows"}, {"up": {"rows": 7}})
    assert items is None
    assert err is not None


def test_over_cap_rejected() -> None:
    big = list(range(DEFAULT_FANOUT + 1))
    items, err = map_items({"source": "up.rows"}, {"up": {"rows": big}})
    assert items is None
    assert err is not None


def test_higher_max_parallel_allows_more_up_to_hard_cap() -> None:
    rows = list(range(DEFAULT_FANOUT + 5))
    items, err = map_items(
        {"source": "up.rows", "max_parallel": HARD_CAP}, {"up": {"rows": rows}}
    )
    assert err is None
    assert items == rows


def test_effective_cap_clamps_to_hard_cap() -> None:
    assert effective_cap({"max_parallel": 10_000}) == HARD_CAP
    assert effective_cap({}) == DEFAULT_FANOUT
    assert effective_cap({"max_parallel": 0}) == DEFAULT_FANOUT
