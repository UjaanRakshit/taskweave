// Stage A authoring: a purely form-based way to build the same graph the drag
// canvas builds. Add typed nodes, edit their config, and wire dependencies with
// dropdowns. This is the functional fallback that always works.

import { useState } from "react";

import type { GraphNode } from "@/api/types";
import { NodeConfigFields, TASK_TYPE_LABELS, TASK_TYPES, defaultConfig } from "./nodeConfig";
import type { GraphDraft } from "./useGraphDraft";
import type { TaskType } from "@/lib/graphValidation";

export function FormAuthoring({ draft }: { draft: GraphDraft }) {
  const { graph } = draft;
  const [newKey, setNewKey] = useState("");
  const [newType, setNewType] = useState<TaskType>("delay");
  const [edgeFrom, setEdgeFrom] = useState("");
  const [edgeTo, setEdgeTo] = useState("");

  const addNode = () => {
    const key = newKey.trim();
    if (!key || graph.nodes.some((n) => n.key === key)) return;
    draft.addNode({ key, type: newType, config: defaultConfig(newType) });
    setNewKey("");
  };

  return (
    <div className="stack">
      <div className="card">
        <strong>Add task</strong>
        <div className="row" style={{ marginTop: 10 }}>
          <input
            placeholder="node key (e.g. fetch)"
            value={newKey}
            onChange={(e) => setNewKey(e.target.value)}
            aria-label="node key"
          />
          <select value={newType} onChange={(e) => setNewType(e.target.value as TaskType)} aria-label="task type">
            {TASK_TYPES.map((t) => (
              <option key={t} value={t}>
                {TASK_TYPE_LABELS[t]}
              </option>
            ))}
          </select>
          <button className="primary" onClick={addNode} disabled={!newKey.trim()}>
            Add
          </button>
        </div>
      </div>

      {graph.nodes.map((node) => (
        <NodeCard key={node.key} node={node} draft={draft} />
      ))}

      <div className="card">
        <strong>Add dependency</strong>
        <div className="row" style={{ marginTop: 10 }}>
          <select value={edgeFrom} onChange={(e) => setEdgeFrom(e.target.value)} aria-label="edge from">
            <option value="">from…</option>
            {graph.nodes.map((n) => (
              <option key={n.key}>{n.key}</option>
            ))}
          </select>
          <span>→</span>
          <select value={edgeTo} onChange={(e) => setEdgeTo(e.target.value)} aria-label="edge to">
            <option value="">to…</option>
            {graph.nodes.map((n) => (
              <option key={n.key}>{n.key}</option>
            ))}
          </select>
          <button
            onClick={() => {
              if (edgeFrom && edgeTo && edgeFrom !== edgeTo) {
                draft.addEdge({ from: edgeFrom, to: edgeTo });
                setEdgeFrom("");
                setEdgeTo("");
              }
            }}
            disabled={!edgeFrom || !edgeTo || edgeFrom === edgeTo}
          >
            Link
          </button>
        </div>
        {graph.edges.length > 0 && (
          <div className="stack" style={{ marginTop: 12 }}>
            {graph.edges.map((e) => (
              <div className="row spread" key={`${e.from}->${e.to}`}>
                <span className="mono">
                  {e.from} → {e.to}
                </span>
                <button className="danger ghost" onClick={() => draft.removeEdge(e.from, e.to)}>
                  remove
                </button>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

function NodeCard({ node, draft }: { node: GraphNode; draft: GraphDraft }) {
  return (
    <div className="card">
      <div className="spread" style={{ marginBottom: 10 }}>
        <div>
          <strong className="mono">{node.key}</strong>{" "}
          <span className="muted">{TASK_TYPE_LABELS[node.type as TaskType] ?? node.type}</span>
        </div>
        <button className="danger ghost" onClick={() => draft.removeNode(node.key)}>
          delete
        </button>
      </div>
      <NodeConfigFields node={node} onChange={(next) => draft.updateNode(node.key, next)} />
    </div>
  );
}
