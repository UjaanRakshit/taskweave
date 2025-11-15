"""Worker process.

Boots and runs the claim-execute-complete loop. M4 adds leases/heartbeats and
the reaper; for now it just keeps pulling attempts off the Postgres queue.
"""

from __future__ import annotations

import os
import signal
import time
from types import FrameType

from common.config import get_settings
from common.logging import configure_logging, get_logger

from worker.runner import run_once

log = get_logger("worker")
_running = True


def _stop(signum: int, frame: FrameType | None) -> None:
    global _running
    log.info("worker_stopping", signal=signum)
    _running = False


def main() -> None:
    settings = get_settings()
    configure_logging(settings)
    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)

    worker_id = f"worker-{os.getpid()}"
    log.info("worker_started", worker_id=worker_id, environment=settings.environment)
    while _running:
        try:
            worked = run_once(worker_id)
        except Exception as exc:  # keep the loop alive on a bad attempt
            log.error("worker_cycle_failed", error=str(exc))
            worked = False
        if not worked:
            time.sleep(0.5)
    log.info("worker_stopped", worker_id=worker_id)


if __name__ == "__main__":
    main()
