"""Retry/backoff math unit tests."""

from __future__ import annotations

from core.retry import compute_backoff, should_retry


def test_should_retry() -> None:
    assert should_retry(1, 3) is True
    assert should_retry(2, 3) is True
    assert should_retry(3, 3) is False
    assert should_retry(1, 1) is False


def test_fixed_backoff() -> None:
    assert compute_backoff("fixed", 1, 500, 0) == 500
    assert compute_backoff("fixed", 5, 500, 0) == 500


def test_exponential_backoff() -> None:
    assert compute_backoff("exponential", 1, 100, 100000) == 100
    assert compute_backoff("exponential", 2, 100, 100000) == 200
    assert compute_backoff("exponential", 3, 100, 100000) == 400


def test_backoff_is_capped() -> None:
    assert compute_backoff("exponential", 20, 100, 1000) == 1000


def test_backoff_zero_base_is_immediate() -> None:
    assert compute_backoff("exponential", 3, 0, 0) == 0
