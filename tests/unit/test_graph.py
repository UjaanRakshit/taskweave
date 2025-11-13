"""Graph validation unit tests (no DB)."""

from __future__ import annotations

from core.graph import validate_graph


def _codes(graph: object) -> set[str]:
    return {e.code for e in validate_graph(graph)}


def _good_graph() -> dict:
    return {
        "nodes": [
            {"key": "a", "type": "http", "config": {"url": "https://example.com"}},
            {"key": "b", "type": "delay", "config": {"delay_ms": 1000}},
        ],
        "edges": [{"from": "a", "to": "b"}],
    }


def test_valid_graph_passes() -> None:
    assert validate_graph(_good_graph()) == []


def test_not_an_object() -> None:
    assert _codes([1, 2, 3]) == {"invalid_graph_structure"}


def test_empty_graph_rejected() -> None:
    assert "empty_graph" in _codes({"nodes": [], "edges": []})


def test_duplicate_node_keys_rejected() -> None:
    graph = {
        "nodes": [
            {"key": "a", "type": "delay", "config": {"delay_ms": 1}},
            {"key": "a", "type": "delay", "config": {"delay_ms": 1}},
        ],
        "edges": [],
    }
    assert "duplicate_node_key" in _codes(graph)


def test_unknown_task_type_rejected() -> None:
    graph = {"nodes": [{"key": "a", "type": "teleport", "config": {}}], "edges": []}
    errors = validate_graph(graph)
    assert any(e.code == "unknown_task_type" and e.locator == "nodes.a" for e in errors)


def test_bad_node_config_rejected() -> None:
    graph = {"nodes": [{"key": "a", "type": "http", "config": {}}], "edges": []}
    assert "invalid_node_config" in _codes(graph)


def test_dangling_edge_rejected() -> None:
    graph = {
        "nodes": [{"key": "a", "type": "delay", "config": {"delay_ms": 1}}],
        "edges": [{"from": "a", "to": "ghost"}],
    }
    errors = validate_graph(graph)
    assert any(e.code == "dangling_edge" and e.locator == "edges[0]" for e in errors)


def test_self_loop_rejected() -> None:
    graph = {
        "nodes": [{"key": "a", "type": "delay", "config": {"delay_ms": 1}}],
        "edges": [{"from": "a", "to": "a"}],
    }
    assert "self_loop" in _codes(graph)


def test_bad_edge_condition_rejected() -> None:
    graph = {
        "nodes": [
            {"key": "a", "type": "delay", "config": {"delay_ms": 1}},
            {"key": "b", "type": "delay", "config": {"delay_ms": 1}},
        ],
        "edges": [{"from": "a", "to": "b", "condition": ""}],
    }
    assert "invalid_edge_condition" in _codes(graph)


def test_cycle_rejected() -> None:
    graph = {
        "nodes": [
            {"key": "a", "type": "delay", "config": {"delay_ms": 1}},
            {"key": "b", "type": "delay", "config": {"delay_ms": 1}},
        ],
        "edges": [{"from": "a", "to": "b"}, {"from": "b", "to": "a"}],
    }
    assert "cycle_detected" in _codes(graph)


def test_too_many_nodes_rejected() -> None:
    nodes = [{"key": f"n{i}", "type": "delay", "config": {"delay_ms": 1}} for i in range(201)]
    assert "too_many_nodes" in _codes({"nodes": nodes, "edges": []})


def test_all_errors_reported_at_once() -> None:
    graph = {
        "nodes": [
            {"key": "a", "type": "nope", "config": {}},
            {"key": "a", "type": "http", "config": {}},
        ],
        "edges": [{"from": "a", "to": "ghost"}],
    }
    codes = _codes(graph)
    assert {
        "unknown_task_type",
        "duplicate_node_key",
        "invalid_node_config",
        "dangling_edge",
    } <= codes
