"""Workflow graph validation.

Pure domain logic: no DB, no FastAPI. Given an authored graph (nodes + edges),
return every problem with it at once, each with a stable code and a locator, so
the API and a future client can show precise per-node/edge errors. A valid graph
returns []. Cycle detection is a Kahn topological sort.
"""

from __future__ import annotations

from dataclasses import dataclass

from core.task_types import TASK_TYPES, validate_node_config

MAX_NODES = 200
MAX_EDGES = 1000


@dataclass(frozen=True)
class GraphError:
    code: str
    locator: str
    message: str


def validate_graph(graph: object) -> list[GraphError]:
    errors: list[GraphError] = []

    if not isinstance(graph, dict):
        return [GraphError("invalid_graph_structure", "graph", "graph must be an object")]

    nodes = graph.get("nodes")
    edges = graph.get("edges")

    if not isinstance(nodes, list):
        errors.append(GraphError("invalid_graph_structure", "nodes", "'nodes' must be a list"))
        nodes = []
    if not isinstance(edges, list):
        errors.append(GraphError("invalid_graph_structure", "edges", "'edges' must be a list"))
        edges = []

    if isinstance(nodes, list) and len(nodes) == 0:
        errors.append(GraphError("empty_graph", "nodes", "a workflow needs at least one node"))
    if len(nodes) > MAX_NODES:
        errors.append(GraphError("too_many_nodes", "nodes", f"at most {MAX_NODES} nodes allowed"))
    if len(edges) > MAX_EDGES:
        errors.append(GraphError("too_many_edges", "edges", f"at most {MAX_EDGES} edges allowed"))

    errors.extend(_validate_nodes(nodes))
    keys = _node_keys(nodes)
    errors.extend(_validate_edges(edges, keys))
    errors.extend(_detect_cycles(edges, keys))

    return errors


def _node_keys(nodes: list[object]) -> set[str]:
    keys: set[str] = set()
    for node in nodes:
        if isinstance(node, dict) and isinstance(node.get("key"), str):
            keys.add(node["key"])
    return keys


def _validate_nodes(nodes: list[object]) -> list[GraphError]:
    errors: list[GraphError] = []
    seen: set[str] = set()

    for index, node in enumerate(nodes):
        if not isinstance(node, dict):
            errors.append(GraphError("invalid_node", f"nodes[{index}]", "node must be an object"))
            continue

        key = node.get("key")
        if not isinstance(key, str) or not key:
            errors.append(
                GraphError(
                    "invalid_node", f"nodes[{index}]", "node 'key' must be a non-empty string"
                )
            )
            key = None
        elif key in seen:
            errors.append(
                GraphError("duplicate_node_key", f"nodes.{key}", f"duplicate node key '{key}'")
            )
        else:
            seen.add(key)

        node_type = node.get("type")
        locator = f"nodes.{key}" if key else f"nodes[{index}]"
        if not isinstance(node_type, str) or node_type not in TASK_TYPES:
            errors.append(
                GraphError("unknown_task_type", locator, f"unknown task type {node_type!r}")
            )
            continue

        for issue in validate_node_config(node_type, node.get("config", {})):
            errors.append(GraphError("invalid_node_config", locator, issue))

    return errors


def _validate_edges(edges: list[object], keys: set[str]) -> list[GraphError]:
    errors: list[GraphError] = []

    for index, edge in enumerate(edges):
        locator = f"edges[{index}]"
        if not isinstance(edge, dict):
            errors.append(GraphError("invalid_edge", locator, "edge must be an object"))
            continue

        src = edge.get("from")
        dst = edge.get("to")
        if src not in keys:
            errors.append(
                GraphError("dangling_edge", locator, f"edge 'from' {src!r} is not a node")
            )
        if dst not in keys:
            errors.append(GraphError("dangling_edge", locator, f"edge 'to' {dst!r} is not a node"))
        if src is not None and src == dst:
            errors.append(GraphError("self_loop", locator, f"edge from {src!r} points to itself"))

        condition = edge.get("condition")
        if condition is not None and (not isinstance(condition, str) or not condition.strip()):
            errors.append(
                GraphError(
                    "invalid_edge_condition", locator, "edge 'condition' must be a non-empty string"
                )
            )

    return errors


def _detect_cycles(edges: list[object], keys: set[str]) -> list[GraphError]:
    adjacency: dict[str, list[str]] = {k: [] for k in keys}
    indegree: dict[str, int] = dict.fromkeys(keys, 0)

    for edge in edges:
        if not isinstance(edge, dict):
            continue
        src = edge.get("from")
        dst = edge.get("to")
        if src in keys and dst in keys and src != dst:
            adjacency[src].append(dst)
            indegree[dst] += 1

    queue = [k for k in keys if indegree[k] == 0]
    visited = 0
    while queue:
        current = queue.pop()
        visited += 1
        for neighbor in adjacency[current]:
            indegree[neighbor] -= 1
            if indegree[neighbor] == 0:
                queue.append(neighbor)

    if visited != len(keys):
        stuck = sorted(k for k in keys if indegree[k] > 0)
        return [GraphError("cycle_detected", "graph", f"graph has a cycle involving {stuck}")]
    return []
