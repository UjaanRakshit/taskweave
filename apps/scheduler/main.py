"""Scheduler + reaper process.

On each interval: sweep expired leases and timeouts (crash recovery), wake due
delay/timer tasks, expire stale webhook callbacks, and — if elected leader —
enqueue runs for due cron schedules.
"""

from __future__ import annotations

import signal
import time
from types import FrameType

from common.config import get_settings
from common.logging import configure_logging, get_logger
from db.session import session_scope

from scheduler.reaper import expire_callbacks_once, reap_once, wake_once
from scheduler.scheduler import enqueue_due

log = get_logger("scheduler")
_running = True


def _stop(signum: int, frame: FrameType | None) -> None:
    global _running
    log.info("scheduler_stopping", signal=signum)
    _running = False


def _tick() -> None:
    reaped, timed_out = reap_once()
    woken = wake_once()
    expired = expire_callbacks_once()
    with session_scope() as session:
        enqueued = enqueue_due(session)
    if reaped or timed_out or woken or expired or enqueued:
        log.info(
            "scheduler_tick",
            leases_reaped=reaped,
            timeouts=timed_out,
            timers_woken=woken,
            callbacks_expired=expired,
            runs_enqueued=enqueued,
        )


def main() -> None:
    settings = get_settings()
    configure_logging(settings)
    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)

    log.info("scheduler_started", environment=settings.environment)
    while _running:
        try:
            _tick()
        except Exception as exc:  # keep the loop alive on a transient DB error
            log.error("scheduler_cycle_failed", error=str(exc))
        time.sleep(settings.reaper_interval_seconds)
    log.info("scheduler_stopped")


if __name__ == "__main__":
    main()
