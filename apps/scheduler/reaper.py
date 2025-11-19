"""The reaper: one sweep of expired leases and timed-out attempts.

Factored out of the process loop so tests can drive a single deterministic sweep.
Each sweep runs in its own transaction and is idempotent: running it twice does
no harm because the second pass finds nothing left to reap.
"""

from __future__ import annotations

from db.execution import reap_expired_leases, reap_timeouts
from db.session import session_scope


def reap_once() -> tuple[int, int]:
    """Run one reaper sweep. Returns (leases_reaped, timeouts_failed)."""
    with session_scope() as session:
        timed_out = reap_timeouts(session)
    with session_scope() as session:
        reaped = reap_expired_leases(session)
    return reaped, timed_out
