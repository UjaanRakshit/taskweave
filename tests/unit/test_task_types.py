"""Per-task-type config validation unit tests (no DB)."""

from __future__ import annotations

from core.task_types import TASK_TYPES, validate_node_config


def test_registry_has_five_v1_types() -> None:
    assert {"http", "delay", "branch", "transform_map", "webhook_wait"} == TASK_TYPES


def test_unknown_type_has_no_config_rules() -> None:
    assert validate_node_config("nope", {}) == []


def test_http_requires_url() -> None:
    assert validate_node_config("http", {}) != []
    assert validate_node_config("http", {"url": "https://x.com"}) == []


def test_http_rejects_bad_method() -> None:
    issues = validate_node_config("http", {"url": "https://x.com", "method": "FETCH"})
    assert issues != []


def test_delay_requires_positive_delay() -> None:
    assert validate_node_config("delay", {"delay_ms": 0}) != []
    assert validate_node_config("delay", {"delay_ms": -1}) != []
    assert validate_node_config("delay", {"delay_ms": 100}) == []


def test_branch_requires_cases() -> None:
    assert validate_node_config("branch", {}) != []
    good = {"cases": [{"when": "a.x == 1", "to": ["b"]}]}
    assert validate_node_config("branch", good) == []


def test_transform_map_requires_source() -> None:
    assert validate_node_config("transform_map", {}) != []
    assert validate_node_config("transform_map", {"source": "a.items"}) == []


def test_webhook_wait_timeout_optional_but_validated() -> None:
    assert validate_node_config("webhook_wait", {}) == []
    assert validate_node_config("webhook_wait", {"timeout_ms": 5000}) == []
    assert validate_node_config("webhook_wait", {"timeout_ms": -1}) != []


def test_config_must_be_object() -> None:
    assert validate_node_config("http", "notadict") != []
