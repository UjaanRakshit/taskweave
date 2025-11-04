"""Redis client and a reachability check for readyz.

Redis is non-authoritative (pub/sub fan-out and rate-limit counters only), so a
failed ping degrades live updates but never corrupts state.
"""

from __future__ import annotations

import redis

from common.config import Settings, get_settings

_client: redis.Redis | None = None


def get_redis(settings: Settings | None = None) -> redis.Redis:
    """Return the process-wide Redis client, building it on first use."""
    global _client
    if _client is None:
        settings = settings or get_settings()
        _client = redis.Redis.from_url(settings.redis_url, decode_responses=True)
    return _client


def check_redis_connection() -> bool:
    """Return True if Redis answers a ping, False otherwise."""
    try:
        return bool(get_redis().ping())
    except Exception:
        return False
