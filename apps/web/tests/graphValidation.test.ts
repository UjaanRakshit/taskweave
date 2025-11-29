// Parity checks for the client-side validator vs the libs/core rules. The codes
// and the all-errors-at-once behavior must match the server so the editor never
// lets through a graph the API would reject (and vice versa).

import { describe, expect, it } from "vitest";

import type { Graph } from "@/api/types";
import { validateGraph } from "@/lib/graphValidation";

function codes(graph: Graph): string[] {
  return validateGraph(graph).map((e) => e.code);
}

describe("validateGraph", () => {
  it("accepts a valid linear graph", () => {
    const g: Graph = {
      nodes: [
        { key: "a", type: "http", config: { url: "https://example.com" } },
        { key: "b", type: "delay", config: { delay_ms: 500 } },
      ],
      edges: [{ from: "a", to: "b" }],
    };
    expect(validateGraph(g)).toEqual([]);
  });

  it("flags an empty graph", () => {
    expect(codes({ nodes: [], edges: [] })).toContain("empty_graph");
  });

  it("flags an unknown task type", () => {
    const g: Graph = { nodes: [{ key: "a", type: "nope", config: {} }], edges: [] };
    expect(codes(g)).toContain("unknown_task_type");
  });

  it("flags bad per-type config", () => {
    const g: Graph = { nodes: [{ key: "a", type: "delay", config: {} }], edges: [] };
    expect(codes(g)).toContain("invalid_node_config");
  });

  it("flags duplicate node keys", () => {
    const g: Graph = {
      nodes: [
        { key: "a", type: "delay", config: { delay_ms: 1 } },
        { key: "a", type: "delay", config: { delay_ms: 1 } },
      ],
      edges: [],
    };
    expect(codes(g)).toContain("duplicate_node_key");
  });

  it("flags dangling and self-loop edges", () => {
    const g: Graph = {
      nodes: [{ key: "a", type: "delay", config: { delay_ms: 1 } }],
      edges: [
        { from: "a", to: "ghost" },
        { from: "a", to: "a" },
      ],
    };
    const c = codes(g);
    expect(c).toContain("dangling_edge");
    expect(c).toContain("self_loop");
  });

  it("detects a cycle", () => {
    const g: Graph = {
      nodes: [
        { key: "a", type: "delay", config: { delay_ms: 1 } },
        { key: "b", type: "delay", config: { delay_ms: 1 } },
      ],
      edges: [
        { from: "a", to: "b" },
        { from: "b", to: "a" },
      ],
    };
    expect(codes(g)).toContain("cycle_detected");
  });

  it("reports every problem at once", () => {
    const g: Graph = {
      nodes: [
        { key: "a", type: "nope", config: {} },
        { key: "b", type: "delay", config: {} },
      ],
      edges: [{ from: "a", to: "ghost" }],
    };
    const c = codes(g);
    expect(c).toContain("unknown_task_type");
    expect(c).toContain("invalid_node_config");
    expect(c).toContain("dangling_edge");
  });
});
