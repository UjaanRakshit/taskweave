"""The v1 task-type registry and per-type config validation.

This is the single place that knows which task types exist and what config each
needs. Graph validation (here) and the worker dispatch (M3+) both read this
registry, so adding a type is a localized change. Only the validate side is wired
in M2; execution lands later.
"""

from __future__ import annotations

Config = dict[str, object]

TASK_TYPES: frozenset[str] = frozenset({"http", "delay", "branch", "transform_map", "webhook_wait"})

_HTTP_METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"}


def _require_str(config: Config, field: str) -> list[str]:
    value = config.get(field)
    if not isinstance(value, str) or not value.strip():
        return [f"'{field}' must be a non-empty string"]
    return []


def _is_positive_number(value: object) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool) and value > 0


def _validate_http(config: Config) -> list[str]:
    issues = _require_str(config, "url")
    method = config.get("method")
    if method is not None and method not in _HTTP_METHODS:
        issues.append(f"'method' must be one of {sorted(_HTTP_METHODS)}")
    return issues


def _validate_delay(config: Config) -> list[str]:
    if not _is_positive_number(config.get("delay_ms")):
        return ["'delay_ms' must be a positive number"]
    return []


def _validate_branch(config: Config) -> list[str]:
    cases = config.get("cases")
    if not isinstance(cases, list) or not cases:
        return ["'cases' must be a non-empty list"]
    issues: list[str] = []
    for i, case in enumerate(cases):
        if not isinstance(case, dict):
            issues.append(f"'cases[{i}]' must be an object")
            continue
        when = case.get("when")
        if not isinstance(when, str) or not when.strip():
            issues.append(f"'cases[{i}].when' must be a non-empty string")
        to = case.get("to")
        if not isinstance(to, list) or not to:
            issues.append(f"'cases[{i}].to' must be a non-empty list")
    return issues


def _validate_transform_map(config: Config) -> list[str]:
    return _require_str(config, "source")


def _validate_webhook_wait(config: Config) -> list[str]:
    timeout = config.get("timeout_ms")
    if timeout is not None and not _is_positive_number(timeout):
        return ["'timeout_ms' must be a positive number when set"]
    return []


_VALIDATORS = {
    "http": _validate_http,
    "delay": _validate_delay,
    "branch": _validate_branch,
    "transform_map": _validate_transform_map,
    "webhook_wait": _validate_webhook_wait,
}


def validate_node_config(type_name: str, config: object) -> list[str]:
    """Return config issue messages for a node of the given type."""
    validator = _VALIDATORS.get(type_name)
    if validator is None:
        return []
    if not isinstance(config, dict):
        return ["'config' must be an object"]
    return validator(config)
