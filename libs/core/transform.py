"""Transform / Map: reshape data and bound fan-out width.

v1 transform reads a list from a dotted path into the merged upstream outputs
(config "source"), optionally caps it, and emits {"items", "count"}. Fan-out is
bounded: the default width is 20 and the hard cap is 100; a list longer than the
effective cap is rejected so a runaway map can never blow up concurrency. Pure.
"""

from __future__ import annotations

from typing import Any

DEFAULT_FANOUT = 20
HARD_CAP = 100


def _resolve_path(data: Any, path: str) -> Any:
    cur = data
    for part in path.split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            return None
    return cur


def effective_cap(config: dict[str, Any]) -> int:
    requested = config.get("max_parallel", DEFAULT_FANOUT)
    if not isinstance(requested, int) or requested < 1:
        requested = DEFAULT_FANOUT
    return min(requested, HARD_CAP)


def map_items(config: dict[str, Any], upstream: dict[str, Any]) -> tuple[list[Any] | None, str | None]:
    """Return (items, error). items is None when the source is invalid/over-cap."""
    source = config.get("source")
    if not isinstance(source, str):
        return None, "'source' must be a string path"
    items = _resolve_path(upstream, source)
    if items is None and "items" in config:
        items = config["items"]
    if not isinstance(items, list):
        return None, f"source {source!r} did not resolve to a list"
    cap = effective_cap(config)
    if len(items) > cap:
        return None, f"fan-out of {len(items)} exceeds cap {cap}"
    return items, None
