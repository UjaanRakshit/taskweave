// Client-side graph validation, mirroring libs/core/graph.py + task_types.py so
// the editor blocks the same invalid graphs the server would reject, with the
// same codes/locators. Kept deliberately close to the Python for easy parity.

import type { Graph, GraphEdge, GraphNode } from "@/api/types";

export const TASK_TYPES = ["http", "delay", "branch", "transform_map", "webhook_wait"] as const;
export type TaskType = (typeof TASK_TYPES)[number];

const HTTP_METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"];

export const MAX_NODES = 200;
export const MAX_EDGES = 1000;

export interface GraphError {
  code: string;
  locator: string;
  message: string;
}

function isPositiveNumber(v: unknown): boolean {
  return typeof v === "number" && Number.isFinite(v) && v > 0;
}

function requireStr(config: Record<string, unknown>, field: string): string[] {
  const v = config[field];
  if (typeof v !== "string" || v.trim() === "") return [`'${field}' must be a non-empty string`];
  return [];
}

function validateConfig(type: string, config: Record<string, unknown>): string[] {
  switch (type) {
    case "http": {
      const issues = requireStr(config, "url");
      const method = config["method"];
      if (method !== undefined && !HTTP_METHODS.includes(method as string)) {
        issues.push(`'method' must be one of ${HTTP_METHODS.join(", ")}`);
      }
      return issues;
    }
    case "delay":
      return isPositiveNumber(config["delay_ms"]) ? [] : ["'delay_ms' must be a positive number"];
    case "branch": {
      const cases = config["cases"];
      if (!Array.isArray(cases) || cases.length === 0) return ["'cases' must be a non-empty list"];
      const issues: string[] = [];
      cases.forEach((c, i) => {
        if (typeof c !== "object" || c === null) {
          issues.push(`'cases[${i}]' must be an object`);
          return;
        }
        const cc = c as Record<string, unknown>;
        if (typeof cc["when"] !== "string" || (cc["when"] as string).trim() === "")
          issues.push(`'cases[${i}].when' must be a non-empty string`);
        if (!Array.isArray(cc["to"]) || (cc["to"] as unknown[]).length === 0)
          issues.push(`'cases[${i}].to' must be a non-empty list`);
      });
      return issues;
    }
    case "transform_map":
      return requireStr(config, "source");
    case "webhook_wait": {
      const t = config["timeout_ms"];
      if (t !== undefined && !isPositiveNumber(t))
        return ["'timeout_ms' must be a positive number when set"];
      return [];
    }
    default:
      return [];
  }
}

function validateNodes(nodes: GraphNode[]): GraphError[] {
  const errors: GraphError[] = [];
  const seen = new Set<string>();
  nodes.forEach((node, index) => {
    const key = node.key;
    let locKey: string | null = key;
    if (typeof key !== "string" || key === "") {
      errors.push({ code: "invalid_node", locator: `nodes[${index}]`, message: "node 'key' must be a non-empty string" });
      locKey = null;
    } else if (seen.has(key)) {
      errors.push({ code: "duplicate_node_key", locator: `nodes.${key}`, message: `duplicate node key '${key}'` });
    } else {
      seen.add(key);
    }
    const locator = locKey ? `nodes.${locKey}` : `nodes[${index}]`;
    if (typeof node.type !== "string" || !TASK_TYPES.includes(node.type as TaskType)) {
      errors.push({ code: "unknown_task_type", locator, message: `unknown task type '${node.type}'` });
      return;
    }
    for (const issue of validateConfig(node.type, node.config ?? {})) {
      errors.push({ code: "invalid_node_config", locator, message: issue });
    }
  });
  return errors;
}

function validateEdges(edges: GraphEdge[], keys: Set<string>): GraphError[] {
  const errors: GraphError[] = [];
  edges.forEach((edge, index) => {
    const locator = `edges[${index}]`;
    if (!keys.has(edge.from))
      errors.push({ code: "dangling_edge", locator, message: `edge 'from' '${edge.from}' is not a node` });
    if (!keys.has(edge.to))
      errors.push({ code: "dangling_edge", locator, message: `edge 'to' '${edge.to}' is not a node` });
    if (edge.from && edge.from === edge.to)
      errors.push({ code: "self_loop", locator, message: `edge from '${edge.from}' points to itself` });
  });
  return errors;
}

function detectCycles(edges: GraphEdge[], keys: Set<string>): GraphError[] {
  const adjacency = new Map<string, string[]>();
  const indegree = new Map<string, number>();
  keys.forEach((k) => {
    adjacency.set(k, []);
    indegree.set(k, 0);
  });
  for (const edge of edges) {
    if (keys.has(edge.from) && keys.has(edge.to) && edge.from !== edge.to) {
      adjacency.get(edge.from)!.push(edge.to);
      indegree.set(edge.to, (indegree.get(edge.to) ?? 0) + 1);
    }
  }
  const queue = [...keys].filter((k) => indegree.get(k) === 0);
  let visited = 0;
  while (queue.length) {
    const cur = queue.pop()!;
    visited += 1;
    for (const n of adjacency.get(cur) ?? []) {
      indegree.set(n, (indegree.get(n) ?? 0) - 1);
      if (indegree.get(n) === 0) queue.push(n);
    }
  }
  if (visited !== keys.size) {
    const stuck = [...keys].filter((k) => (indegree.get(k) ?? 0) > 0).sort();
    return [{ code: "cycle_detected", locator: "graph", message: `graph has a cycle involving ${stuck.join(", ")}` }];
  }
  return [];
}

export function validateGraph(graph: Graph): GraphError[] {
  const errors: GraphError[] = [];
  const nodes = graph.nodes ?? [];
  const edges = graph.edges ?? [];

  if (nodes.length === 0)
    errors.push({ code: "empty_graph", locator: "nodes", message: "a workflow needs at least one node" });
  if (nodes.length > MAX_NODES)
    errors.push({ code: "too_many_nodes", locator: "nodes", message: `at most ${MAX_NODES} nodes allowed` });
  if (edges.length > MAX_EDGES)
    errors.push({ code: "too_many_edges", locator: "edges", message: `at most ${MAX_EDGES} edges allowed` });

  errors.push(...validateNodes(nodes));
  const keys = new Set(nodes.filter((n) => typeof n.key === "string").map((n) => n.key));
  errors.push(...validateEdges(edges, keys));
  errors.push(...detectCycles(edges, keys));
  return errors;
}
