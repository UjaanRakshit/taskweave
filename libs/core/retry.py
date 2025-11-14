"""Retry policy math. Pure and deterministic so it is trivially unit-testable.

Used by the execution engine when a task fails: decide whether another attempt
is allowed and how long to wait before it becomes claimable.
"""

from __future__ import annotations


def should_retry(attempts_count: int, max_attempts: int) -> bool:
    """True if another attempt is allowed after attempts_count have been made."""
    return attempts_count < max_attempts


def compute_backoff(strategy: str, attempt_no: int, base_ms: int, max_ms: int) -> int:
    """Delay in ms before retry number attempt_no (1-based).

    "fixed" always waits base_ms. "exponential" waits base_ms * 2^(n-1), capped
    at max_ms. A base of 0 means retry immediately (handy in tests).
    """
    if attempt_no < 1:
        attempt_no = 1
    if strategy == "exponential":
        delay = base_ms * (2 ** (attempt_no - 1))
    else:
        delay = base_ms
    if max_ms and max_ms > 0:
        delay = min(delay, max_ms)
    return int(delay)
