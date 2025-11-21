"""Real-time event transport over Redis pub/sub.

State changes are published to a per-run channel after the transaction commits,
so a subscriber never sees an event for a change that did not durably land. This
module is transport only (Redis + JSON); it imports no models, so the db layer
can build event payloads and call publish_event without a circular import.

Fan-out is best-effort: Postgres is the source of truth, so a Redis outage drops
live updates (a reconnecting client re-syncs from the snapshot) but never loses
state. Publishing failures are logged, never raised.
"""

from __future__ import annotations

import json
import uuid
from typing import Any

from common.logging import get_logger
from common.redis_client import get_redis

log = get_logger("events")


def channel_for(run_id: uuid.UUID | str) -> str:
    return f"tw:run:{run_id}"


def publish_event(run_id: uuid.UUID | str, event: dict[str, Any]) -> None:
    """Publish one event to a run's channel. Best-effort; never raises."""
    try:
        get_redis().publish(channel_for(run_id), json.dumps(event))
    except Exception as exc:  # Redis is non-authoritative; degrade quietly
        log.warning("event_publish_failed", run_id=str(run_id), error=str(exc))
