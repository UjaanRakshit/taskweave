"""Conditional-branch evaluation over upstream task outputs.

A branch node config is a list of cases, each {"when": <expr>, "to": [keys]}.
The first case whose condition is true selects its downstream node keys; an
unmatched branch selects nothing (all downstream paths skip). Conditions are a
tiny safe grammar, never eval(): "<dotted.path> <op> <literal>", plus the bare
words true/else/default which always match (a catch-all case).

Pure: no DB, no I/O.
"""

from __future__ import annotations

import operator
from typing import Any

_OPS = {
    "==": operator.eq,
    "!=": operator.ne,
    "<": operator.lt,
    "<=": operator.le,
    ">": operator.gt,
    ">=": operator.ge,
}

_ALWAYS = {"true", "else", "default"}


def _resolve_path(data: Any, path: str) -> Any:
    cur = data
    for part in path.split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            return None
    return cur


def _parse_literal(raw: str) -> Any:
    if (raw.startswith('"') and raw.endswith('"')) or (raw.startswith("'") and raw.endswith("'")):
        return raw[1:-1]
    low = raw.lower()
    if low == "true":
        return True
    if low == "false":
        return False
    if low == "null":
        return None
    try:
        return int(raw)
    except ValueError:
        pass
    try:
        return float(raw)
    except ValueError:
        return raw


def evaluate_condition(when: str, upstream: dict[str, Any]) -> bool:
    expr = when.strip()
    if expr.lower() in _ALWAYS:
        return True
    parts = expr.split(None, 2)
    if len(parts) != 3:
        return False
    path, op, raw = parts
    if op not in _OPS:
        return False
    left = _resolve_path(upstream, path)
    right = _parse_literal(raw)
    try:
        return bool(_OPS[op](left, right))
    except TypeError:
        return False


def select_branches(config: dict[str, Any], upstream: dict[str, Any]) -> list[str]:
    """Return the downstream node keys selected by the first matching case."""
    cases = config.get("cases", [])
    if not isinstance(cases, list):
        return []
    for case in cases:
        if not isinstance(case, dict):
            continue
        when = case.get("when", "")
        to = case.get("to", [])
        if isinstance(when, str) and isinstance(to, list) and evaluate_condition(when, upstream):
            return [str(k) for k in to]
    return []
