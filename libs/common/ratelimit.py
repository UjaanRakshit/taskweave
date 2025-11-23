"""Redis token-bucket rate limiting.

A fixed-window counter per key with a TTL: the first request in a window sets
the count to 1 with an expiry, each subsequent INCR bumps it, and once the count
exceeds the limit we reject until the window rolls over. Retry-After is the
remaining TTL on the window key.

Redis is non-authoritative here, so the limiter FAILS OPEN: if Redis is
unreachable the check allows the request (logged), never blocking real traffic
because of an ops dependency.
"""

from __future__ import annotations

from dataclasses import dataclass

from common.logging import get_logger
from common.redis_client import get_redis

log = get_logger("ratelimit")


@dataclass
class RateLimitResult:
    allowed: bool
    retry_after: int = 0


def check_rate_limit(key: str, *, limit: int, window_seconds: int) -> RateLimitResult:
    """Count one request against a fixed window. Fails open on Redis error."""
    try:
        redis = get_redis()
        count = redis.incr(key)
        if count == 1:
            redis.expire(key, window_seconds)
        if count > limit:
            ttl = redis.ttl(key)
            retry_after = ttl if isinstance(ttl, int) and ttl > 0 else window_seconds
            return RateLimitResult(allowed=False, retry_after=retry_after)
        return RateLimitResult(allowed=True)
    except Exception as exc:  # fail open: never block on a limiter outage
        log.warning("rate_limit_unavailable", error=str(exc))
        return RateLimitResult(allowed=True)
