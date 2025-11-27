// Shared editable-graph state with undo/redo. Both the form authoring (Stage A)
// and the drag canvas (Stage B) drive the same draft, so switching tabs keeps
// one source of truth and saving mints a version from it.

import { useCallback, useMemo, useState } from "react";

import type { Graph, GraphEdge, GraphNode } from "@/api/types";
import { validateGraph, type GraphError } from "@/lib/graphValidation";

export interface GraphDraft {
  graph: Graph;
  errors: GraphError[];
  isValid: boolean;
  canUndo: boolean;
  canRedo: boolean;
  setGraph: (next: Graph) => void;
  addNode: (node: GraphNode) => void;
  updateNode: (key: string, next: GraphNode) => void;
  removeNode: (key: string) => void;
  addEdge: (edge: GraphEdge) => void;
  removeEdge: (from: string, to: string) => void;
  undo: () => void;
  redo: () => void;
}

const EMPTY: Graph = { nodes: [], edges: [] };

export function useGraphDraft(initial: Graph = EMPTY): GraphDraft {
  const [history, setHistory] = useState<Graph[]>([initial]);
  const [cursor, setCursor] = useState(0);

  const graph = history[cursor] ?? EMPTY;

  const commit = useCallback(
    (next: Graph) => {
      setHistory((h) => {
        const trimmed = h.slice(0, cursor + 1);
        return [...trimmed, next];
      });
      setCursor((c) => c + 1);
    },
    [cursor],
  );

  const setGraph = useCallback((next: Graph) => commit(next), [commit]);

  const addNode = useCallback(
    (node: GraphNode) => commit({ ...graph, nodes: [...graph.nodes, node] }),
    [commit, graph],
  );

  const updateNode = useCallback(
    (key: string, next: GraphNode) =>
      commit({ ...graph, nodes: graph.nodes.map((n) => (n.key === key ? next : n)) }),
    [commit, graph],
  );

  const removeNode = useCallback(
    (key: string) =>
      commit({
        nodes: graph.nodes.filter((n) => n.key !== key),
        edges: graph.edges.filter((e) => e.from !== key && e.to !== key),
      }),
    [commit, graph],
  );

  const addEdge = useCallback(
    (edge: GraphEdge) => {
      if (graph.edges.some((e) => e.from === edge.from && e.to === edge.to)) return;
      commit({ ...graph, edges: [...graph.edges, edge] });
    },
    [commit, graph],
  );

  const removeEdge = useCallback(
    (from: string, to: string) =>
      commit({ ...graph, edges: graph.edges.filter((e) => !(e.from === from && e.to === to)) }),
    [commit, graph],
  );

  const undo = useCallback(() => setCursor((c) => Math.max(0, c - 1)), []);
  const redo = useCallback(() => setCursor((c) => Math.min(history.length - 1, c + 1)), [history.length]);

  const errors = useMemo(() => validateGraph(graph), [graph]);

  return {
    graph,
    errors,
    isValid: errors.length === 0,
    canUndo: cursor > 0,
    canRedo: cursor < history.length - 1,
    setGraph,
    addNode,
    updateNode,
    removeNode,
    addEdge,
    removeEdge,
    undo,
    redo,
  };
}
