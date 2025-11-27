// Types mirroring the API response shapes (apps/api/schemas.py).

export interface ErrorDetail {
  code?: string;
  field?: string;
  issue?: string;
}

export interface ErrorEnvelope {
  error: {
    code: string;
    message: string;
    details: ErrorDetail[];
    request_id: string | null;
  };
}

export interface Page<T> {
  data: T[];
  next_cursor: string | null;
}

export interface Me {
  tenant_id: string;
  kind: string;
  user_id: string | null;
  api_key_id: string | null;
}

export interface Workflow {
  id: string;
  tenant_id: string;
  name: string;
  current_version_id: string | null;
  created_at: string;
  updated_at: string;
}

export interface WorkflowVersion {
  id: string;
  workflow_id: string;
  version_no: number;
  graph: Graph;
  created_at: string;
}

export interface GraphNode {
  key: string;
  type: string;
  config: Record<string, unknown>;
  retry?: Record<string, unknown>;
  timeout_ms?: number;
}

export interface GraphEdge {
  from: string;
  to: string;
  condition?: string;
  continue_on_failure?: boolean;
}

export interface Graph {
  nodes: GraphNode[];
  edges: GraphEdge[];
}

export type RunState =
  | "pending"
  | "running"
  | "succeeded"
  | "failed"
  | "canceled";

export interface Run {
  id: string;
  tenant_id: string;
  workflow_id: string;
  version_id: string;
  state: RunState;
  trigger: string;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
}

export type TaskState =
  | "pending"
  | "ready"
  | "running"
  | "waiting"
  | "retrying"
  | "succeeded"
  | "failed"
  | "skipped";

export interface Task {
  id: string;
  run_id: string;
  node_key: string;
  type: string;
  state: TaskState;
  output: Record<string, unknown> | null;
  attempts_count: number;
  created_at: string;
  updated_at: string;
}

export interface Attempt {
  id: string;
  task_id: string;
  run_id: string;
  attempt_no: number;
  state: string;
  worker_id: string | null;
  started_at: string | null;
  finished_at: string | null;
  error: Record<string, unknown> | null;
  created_at: string;
}

export interface Schedule {
  id: string;
  tenant_id: string;
  workflow_id: string;
  cron: string;
  timezone: string;
  enabled: boolean;
  last_fired_at: string | null;
  next_fire_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface ApiKey {
  id: string;
  name: string;
  prefix: string;
  created_at: string;
  last_used_at: string | null;
  revoked_at: string | null;
}

export interface ApiKeyCreated extends ApiKey {
  secret: string;
}

// WebSocket message shapes from apps/api/routes/ws.py
export interface WsTaskLite {
  id: string;
  node_key: string;
  type: string;
  state: TaskState;
  attempts_count: number;
}

export interface SnapshotMessage {
  type: "snapshot";
  run_id: string;
  run: { id: string; state: RunState; trigger: string; started_at: string | null; finished_at: string | null };
  tasks: WsTaskLite[];
}

export interface TaskUpdateMessage {
  type: "task.updated";
  run_id: string;
  task: { id: string; node_key: string; state: TaskState; attempts_count: number };
}

export interface RunUpdateMessage {
  type: "run.updated";
  run_id: string;
  run: { id: string; state: RunState; started_at: string | null; finished_at: string | null };
}

export type WsMessage = SnapshotMessage | TaskUpdateMessage | RunUpdateMessage;
