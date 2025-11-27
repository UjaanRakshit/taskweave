// Thin fetch wrapper that speaks the API's error envelope. Every non-2xx body is
// the standard {error:{code,message,details,request_id}}; we surface it as an
// ApiError so callers (and the global query error handler) can render it.

import type { ErrorDetail, ErrorEnvelope } from "./types";

export class ApiError extends Error {
  status: number;
  code: string;
  details: ErrorDetail[];
  requestId: string | null;

  constructor(status: number, env: ErrorEnvelope["error"]) {
    super(env.message);
    this.name = "ApiError";
    this.status = status;
    this.code = env.code;
    this.details = env.details ?? [];
    this.requestId = env.request_id;
  }
}

async function parseError(res: Response): Promise<ApiError> {
  try {
    const body = (await res.json()) as ErrorEnvelope;
    if (body?.error) return new ApiError(res.status, body.error);
  } catch {
    // fall through to a generic error below
  }
  return new ApiError(res.status, {
    code: "http_error",
    message: res.statusText || `request failed (${res.status})`,
    details: [],
    request_id: null,
  });
}

export interface RequestOptions {
  method?: string;
  body?: unknown;
  headers?: Record<string, string>;
}

export async function request<T>(path: string, opts: RequestOptions = {}): Promise<T> {
  const headers: Record<string, string> = { ...opts.headers };
  let body: BodyInit | undefined;
  if (opts.body !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(opts.body);
  }
  const res = await fetch(path, {
    method: opts.method ?? "GET",
    headers,
    body,
    credentials: "same-origin",
  });
  if (!res.ok) throw await parseError(res);
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}
