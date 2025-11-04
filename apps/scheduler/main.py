"""Scheduler + reaper process stub.

Boots, logs, and idles. The real scheduler (cron + leader election) and reaper
(expired-lease sweep) land in M4/M5. For now it just proves the container starts
and stays up.
"""

from __future__ import annotations

import signal
import time
from types import FrameType

from common.config import get_settings
from common.logging import configure_logging, get_logger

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
        time.sleep(1)
    log.info("scheduler_stopped")


if __name__ == "__main__":
    main()
