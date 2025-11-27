// Per-task-type config editors. Each task type gets purpose-built fields; the
// shape produced matches what libs/core validates and the worker executes.

import type { GraphNode } from "@/api/types";
import { TASK_TYPES, type TaskType } from "@/lib/graphValidation";

export const TASK_TYPE_LABELS: Record<TaskType, string> = {
  http: "HTTP request",
  delay: "Delay / timer",
  branch: "Conditional branch",
  transform_map: "Transform / map",
  webhook_wait: "Wait for webhook",
};

export function defaultConfig(type: TaskType): Record<string, unknown> {
  switch (type) {
    case "http":
      return { url: "https://example.com", method: "GET" };
    case "delay":
      return { delay_ms: 1000 };
    case "branch":
      return { cases: [{ when: "true", to: [] }] };
    case "transform_map":
      return { source: "upstream.items" };
    case "webhook_wait":
      return {};
  }
}

export { TASK_TYPES };

function setField(node: GraphNode, field: string, value: unknown): GraphNode {
  return { ...node, config: { ...node.config, [field]: value } };
}

export function NodeConfigFields({
  node,
  onChange,
}: {
  node: GraphNode;
  onChange: (next: GraphNode) => void;
}) {
  const cfg = node.config ?? {};
  switch (node.type) {
    case "http":
      return (
        <>
          <div className="field">
            <label>URL</label>
            <input
              value={String(cfg["url"] ?? "")}
              onChange={(e) => onChange(setField(node, "url", e.target.value))}
            />
          </div>
          <div className="field">
            <label>Method</label>
            <select
              value={String(cfg["method"] ?? "GET")}
              onChange={(e) => onChange(setField(node, "method", e.target.value))}
            >
              {["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"].map((m) => (
                <option key={m}>{m}</option>
              ))}
            </select>
          </div>
        </>
      );
    case "delay":
      return (
        <div className="field">
          <label>Delay (ms)</label>
          <input
            type="number"
            min={1}
            value={Number(cfg["delay_ms"] ?? 0)}
            onChange={(e) => onChange(setField(node, "delay_ms", Number(e.target.value)))}
          />
        </div>
      );
    case "transform_map":
      return (
        <div className="field">
          <label>Source path (dotted, into upstream outputs)</label>
          <input
            value={String(cfg["source"] ?? "")}
            onChange={(e) => onChange(setField(node, "source", e.target.value))}
          />
        </div>
      );
    case "webhook_wait":
      return (
        <div className="field">
          <label>Timeout (ms, optional)</label>
          <input
            type="number"
            min={1}
            value={cfg["timeout_ms"] !== undefined ? Number(cfg["timeout_ms"]) : ""}
            onChange={(e) =>
              onChange(
                setField(
                  node,
                  "timeout_ms",
                  e.target.value === "" ? undefined : Number(e.target.value),
                ),
              )
            }
          />
        </div>
      );
    case "branch":
      return <BranchConfig node={node} onChange={onChange} />;
    default:
      return null;
  }
}

interface BranchCase {
  when: string;
  to: string[];
}

function BranchConfig({ node, onChange }: { node: GraphNode; onChange: (n: GraphNode) => void }) {
  const cases = (node.config["cases"] as BranchCase[]) ?? [];
  const update = (next: BranchCase[]) => onChange(setField(node, "cases", next));
  return (
    <div className="field">
      <label>Cases (first matching wins; targets are downstream node keys)</label>
      <div className="stack">
        {cases.map((c, i) => (
          <div className="row" key={i}>
            <input
              placeholder="when (e.g. up.v == 5, or else)"
              value={c.when}
              onChange={(e) => {
                const next = [...cases];
                next[i] = { ...c, when: e.target.value };
                update(next);
              }}
            />
            <input
              placeholder="to (comma-separated keys)"
              value={c.to.join(",")}
              onChange={(e) => {
                const next = [...cases];
                next[i] = { ...c, to: e.target.value.split(",").map((s) => s.trim()).filter(Boolean) };
                update(next);
              }}
            />
            <button type="button" className="danger" onClick={() => update(cases.filter((_, j) => j !== i))}>
              ✕
            </button>
          </div>
        ))}
        <button type="button" onClick={() => update([...cases, { when: "true", to: [] }])}>
          Add case
        </button>
      </div>
    </div>
  );
}
