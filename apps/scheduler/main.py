"""Scheduler + reaper process.

Runs the reaper sweep on a fixed interval: detect dead workers (expired leases)
and timed-out attempts, then re-queue or terminal-fail them. The cron scheduler
and leader election land in M5; for now this process is the reaper.
"""

from __future__ import annotations

import signal
import time
from types import FrameType

from common.config import get_settings
from common.logging import configure_logging, get_logger

from scheduler.reaper import reap_once

log = get_logger("scheduler")
_running = True


def _stop(signum: int, frame: FrameType | None) -> None:
    global _running
    log.info("scheduler_stopping", signal=signum)
    _running = False


def main() -> None:
    settings = get_settings()
    configure_logging(settings)
    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)

    log.info("scheduler_started", environment=settings.environment)
    while _running:
        try:
            reaped, timed_out = reap_once()
            if reaped or timed_out:
                log.info("reaper_swept", leases_reaped=reaped, timeouts=timed_out)
        except Exception as exc:  # keep the loop alive on a transient DB error
            log.error("reaper_cycle_failed", error=str(exc))
        time.sleep(settings.reaper_interval_seconds)
    log.info("scheduler_stopped")


if __name__ == "__main__":
    main()
