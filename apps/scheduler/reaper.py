"""The reaper: deterministic single sweeps of background maintenance.

Factored out of the process loop so tests can drive one sweep at a time. Each
sweep runs in its own transaction and is idempotent: a second pass finds nothing
left to do. Covers crash recovery (expired leases, timeouts) plus M5 durable
waits (timer wake-ups and expired webhook callbacks).
"""

from __future__ import annotations

from db.execution import expire_callbacks, reap_expired_leases, reap_timeouts, wake_timers
from db.session import session_scope


def reap_once() -> tuple[int, int]:
    """Run one reaper sweep. Returns (leases_reaped, timeouts_failed)."""
    with session_scope() as session:
        timed_out = reap_timeouts(session)
    with session_scope() as session:
        reaped = reap_expired_leases(session)
    return reaped, timed_out


def wake_once() -> int:
    """Resume delay/timer tasks whose wake time has passed."""
    with session_scope() as session:
        return wake_timers(session)


def expire_callbacks_once() -> int:
    """Fail webhook tasks whose callback token expired unconsumed."""
    with session_scope() as session:
        return expire_callbacks(session)
