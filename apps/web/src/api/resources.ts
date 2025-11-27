// Typed wrappers over each API endpoint. Components call these via TanStack Query.

import { request } from "./client";
import type {
  ApiKey,
  ApiKeyCreated,
  Attempt,
  Graph,
  Me,
  Page,
  Run,
  Schedule,
  Workflow,
  WorkflowVersion,
} from "./types";

function withCursor(base: string, cursor: string | null, limit = 50): string {
  const params = new URLSearchParams();
  params.set("limit", String(limit));
  if (cursor) params.set("cursor", cursor);
  return `${base}?${params.toString()}`;
}

// --- auth ---
export const auth = {
  signup: (email: string, password: string) =>
    request<Me>("/api/v1/auth/signup", { method: "POST", body: { email, password } }),
  login: (email: string, password: string) =>
    request<Me>("/api/v1/auth/login", { method: "POST", body: { email, password } }),
  logout: () => request<void>("/api/v1/auth/logout", { method: "POST" }),
  me: () => request<Me>("/api/v1/auth/me"),
};

// --- workflows ---
export const workflows = {
  list: (cursor: string | null = null) =>
    request<Page<Workflow>>(withCursor("/api/v1/workflows", cursor)),
  get: (id: string) => request<Workflow>(`/api/v1/workflows/${id}`),
  create: (name: string) =>
    request<Workflow>("/api/v1/workflows", { method: "POST", body: { name } }),
  rename: (id: string, name: string) =>
    request<Workflow>(`/api/v1/workflows/${id}`, { method: "PATCH", body: { name } }),
  listVersions: (id: string, cursor: string | null = null) =>
    request<Page<WorkflowVersion>>(withCursor(`/api/v1/workflows/${id}/versions`, cursor)),
  createVersion: (id: string, graph: Graph) =>
    request<WorkflowVersion>(`/api/v1/workflows/${id}/versions`, {
      method: "POST",
      body: { graph },
    }),
};

// --- runs ---
export const runs = {
  list: (cursor: string | null = null) =>
    request<Page<Run>>(withCursor("/api/v1/runs", cursor)),
  get: (id: string) => request<Run>(`/api/v1/runs/${id}`),
  trigger: (workflowId: string, versionId?: string) =>
    request<Run>(`/api/v1/workflows/${workflowId}/runs`, {
      method: "POST",
      body: versionId ? { version_id: versionId } : {},
    }),
  cancel: (id: string) => request<Run>(`/api/v1/runs/${id}/cancel`, { method: "POST" }),
  tasks: (id: string, cursor: string | null = null) =>
    request<Page<import("./types").Task>>(withCursor(`/api/v1/runs/${id}/tasks`, cursor, 200)),
  audit: (id: string, cursor: string | null = null) =>
    request<Page<Attempt>>(withCursor(`/api/v1/runs/${id}/audit`, cursor, 200)),
};

// --- schedules ---
export const schedules = {
  listForWorkflow: (workflowId: string, cursor: string | null = null) =>
    request<Page<Schedule>>(withCursor(`/api/v1/workflows/${workflowId}/schedules`, cursor)),
  create: (workflowId: string, cron: string, timezone: string) =>
    request<Schedule>(`/api/v1/workflows/${workflowId}/schedules`, {
      method: "POST",
      body: { cron, timezone },
    }),
  update: (id: string, patch: { cron?: string; timezone?: string; enabled?: boolean }) =>
    request<Schedule>(`/api/v1/schedules/${id}`, { method: "PATCH", body: patch }),
  remove: (id: string) => request<void>(`/api/v1/schedules/${id}`, { method: "DELETE" }),
};

// --- api keys ---
export const apiKeys = {
  list: (cursor: string | null = null) =>
    request<Page<ApiKey>>(withCursor("/api/v1/api-keys", cursor)),
  create: (name: string) =>
    request<ApiKeyCreated>("/api/v1/api-keys", { method: "POST", body: { name } }),
  revoke: (id: string) => request<void>(`/api/v1/api-keys/${id}`, { method: "DELETE" }),
};
