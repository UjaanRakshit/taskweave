// The visual centerpiece: the workflow DAG with nodes animating through task
// states as WS deltas arrive. Layout/edges come from the static graph; per-node
// color/pulse/badge come from the live stream.

import { useMemo, type CSSProperties } from "react";
import ReactFlow, { Background, Controls, Handle, Position, type Edge, type Node, type NodeProps } from "reactflow";

import type { Graph } from "@/api/types";
import { layout } from "@/editor/layout";
import { stateColor } from "@/lib/states";
import type { RunStreamTask } from "./useRunStream";

interface LiveNodeData {
  label: string;
  type: string;
  state: string;
  attempts: number;
}

function LiveNode({ data }: NodeProps<LiveNodeData>) {
  const color = stateColor(data.state);
  const isRunning = data.state === "running";
  const isWaiting = data.state === "waiting";
  const isRetry = data.state === "retrying";
  return (
    <div className={`tw-node ${isRunning ? "running" : ""}`} style={{ borderColor: color }}>
      <Handle type="target" position={Position.Left} />
      <div className="node-key">{data.label}</div>
      <div className="node-type">{data.type}</div>
      <div className="row" style={{ gap: 6, marginTop: 4 }}>
        <span className="badge" style={{ "--badge-color": color } as CSSProperties}>
          {data.state}
        </span>
        {isWaiting && <span className="muted">⏳ waiting</span>}
        {isRetry && <span className="muted">↻ {data.attempts}</span>}
      </div>
      <Handle type="source" position={Position.Right} />
    </div>
  );
}

const NODE_TYPES = { live: LiveNode };

export function LiveRunCanvas({
  graph,
  tasks,
}: {
  graph: Graph;
  tasks: Record<string, RunStreamTask>;
}) {
  const { nodes, edges } = useMemo(() => {
    const base: Node[] = graph.nodes.map((n) => {
      const live = tasks[n.key];
      const data: LiveNodeData = {
        label: n.key,
        type: n.type,
        state: live?.state ?? "pending",
        attempts: live?.attempts_count ?? 0,
      };
      return { id: n.key, type: "live", data, position: { x: 0, y: 0 } };
    });
    const e: Edge[] = graph.edges.map((edge) => {
      const srcState = tasks[edge.from]?.state;
      const active = srcState === "succeeded";
      return {
        id: `${edge.from}->${edge.to}`,
        source: edge.from,
        target: edge.to,
        animated: srcState === "running",
        style: { stroke: active ? "var(--tw-state-succeeded)" : "var(--tw-border-strong)" },
      };
    });
    return { nodes: layout(base, e), edges: e };
  }, [graph, tasks]);

  return (
    <div className="card" style={{ padding: 0, overflow: "hidden", height: 480 }}>
      <ReactFlow
        nodes={nodes}
        edges={edges}
        nodeTypes={NODE_TYPES}
        fitView
        proOptions={{ hideAttribution: true }}
        nodesDraggable={false}
        nodesConnectable={false}
      >
        <Background color="var(--tw-border-strong)" gap={18} />
        <Controls showInteractive={false} />
      </ReactFlow>
    </div>
  );
}
