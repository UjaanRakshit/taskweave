// Stage B authoring: a React Flow canvas over the same GraphDraft. A palette adds
// typed nodes, edges are drawn by connecting handles, dagre auto-lays-out, and a
// side panel edits the selected node. Undo/redo come from the draft history.

import { useCallback, useMemo, useState } from "react";
import ReactFlow, {
  Background,
  Controls,
  type Connection,
  type Edge,
  type Node,
  type NodeMouseHandler,
} from "reactflow";

import type { GraphNode } from "@/api/types";
import { stateColor } from "@/lib/states";
import { NodeConfigFields, TASK_TYPE_LABELS, TASK_TYPES, defaultConfig } from "./nodeConfig";
import { layout } from "./layout";
import type { GraphDraft } from "./useGraphDraft";
import type { TaskType } from "@/lib/graphValidation";

export function DragCanvas({ draft }: { draft: GraphDraft }) {
  const { graph } = draft;
  const [selected, setSelected] = useState<string | null>(null);

  const rfNodes = useMemo<Node[]>(() => {
    const base: Node[] = graph.nodes.map((n) => ({
      id: n.key,
      data: { label: nodeLabel(n) },
      position: { x: 0, y: 0 },
      style: {
        border: `2px solid ${n.key === selected ? "var(--accent)" : "var(--border)"}`,
        borderRadius: 8,
        background: "var(--surface-2)",
        color: "var(--text)",
        fontSize: 13,
        width: 150,
      },
    }));
    const edges: Edge[] = graph.edges.map((e) => ({
      id: `${e.from}->${e.to}`,
      source: e.from,
      target: e.to,
    }));
    return layout(base, edges);
  }, [graph, selected]);

  const rfEdges = useMemo<Edge[]>(
    () =>
      graph.edges.map((e) => ({
        id: `${e.from}->${e.to}`,
        source: e.from,
        target: e.to,
        animated: false,
        style: { stroke: "var(--border)" },
      })),
    [graph.edges],
  );

  const onConnect = useCallback(
    (c: Connection) => {
      if (c.source && c.target && c.source !== c.target) {
        draft.addEdge({ from: c.source, to: c.target });
      }
    },
    [draft],
  );

  const onNodeClick = useCallback<NodeMouseHandler>((_e, node) => setSelected(node.id), []);

  const addNode = (type: TaskType) => {
    const base = type.slice(0, 4);
    let i = 1;
    let key = `${base}${i}`;
    const existing = new Set(graph.nodes.map((n) => n.key));
    while (existing.has(key)) key = `${base}${++i}`;
    draft.addNode({ key, type, config: defaultConfig(type) });
    setSelected(key);
  };

  const selectedNode = graph.nodes.find((n) => n.key === selected) ?? null;

  return (
    <div className="split">
      <div className="card" style={{ padding: 0, overflow: "hidden", position: "relative" }}>
        <div className="row" style={{ position: "absolute", zIndex: 5, padding: 10, flexWrap: "wrap" }}>
          {TASK_TYPES.map((t) => (
            <button key={t} onClick={() => addNode(t)} title={`Add ${TASK_TYPE_LABELS[t]}`}>
              + {t}
            </button>
          ))}
          <button onClick={draft.undo} disabled={!draft.canUndo}>
            undo
          </button>
          <button onClick={draft.redo} disabled={!draft.canRedo}>
            redo
          </button>
        </div>
        <div style={{ height: 480 }}>
          <ReactFlow
            nodes={rfNodes}
            edges={rfEdges}
            onConnect={onConnect}
            onNodeClick={onNodeClick}
            fitView
            proOptions={{ hideAttribution: true }}
          >
            <Background color="var(--border)" gap={18} />
            <Controls />
          </ReactFlow>
        </div>
      </div>

      <div className="card" style={{ overflow: "auto" }}>
        {selectedNode ? (
          <NodePanel node={selectedNode} draft={draft} onDeselect={() => setSelected(null)} />
        ) : (
          <div className="muted">Select a node to edit its config, or add one from the palette.</div>
        )}
      </div>
    </div>
  );
}

function nodeLabel(n: GraphNode): string {
  return `${n.key}\n${n.type}`;
}

function NodePanel({
  node,
  draft,
  onDeselect,
}: {
  node: GraphNode;
  draft: GraphDraft;
  onDeselect: () => void;
}) {
  return (
    <div>
      <div className="spread" style={{ marginBottom: 10 }}>
        <strong className="mono" style={{ color: stateColor("ready") }}>
          {node.key}
        </strong>
        <button
          className="danger ghost"
          onClick={() => {
            draft.removeNode(node.key);
            onDeselect();
          }}
        >
          delete
        </button>
      </div>
      <div className="muted" style={{ marginBottom: 12 }}>
        {TASK_TYPE_LABELS[node.type as TaskType] ?? node.type}
      </div>
      <NodeConfigFields node={node} onChange={(next) => draft.updateNode(node.key, next)} />
    </div>
  );
}
