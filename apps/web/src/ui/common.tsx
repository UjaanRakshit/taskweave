// Small shared presentational pieces used across pages.

import type { ReactNode } from "react";

import { stateColor } from "@/lib/states";

export function StateBadge({ state }: { state: string }) {
  return (
    <span className="badge" style={{ background: stateColor(state) }}>
      {state}
    </span>
  );
}

export function Spinner() {
  return <span className="spinner" aria-label="loading" />;
}

export function Loading({ label = "Loading" }: { label?: string }) {
  return (
    <div className="empty">
      <Spinner />
      <div style={{ marginTop: 10 }}>{label}…</div>
    </div>
  );
}

export function EmptyState({ title, hint }: { title: string; hint?: string }) {
  return (
    <div className="empty">
      <div style={{ fontSize: 16, color: "var(--text)" }}>{title}</div>
      {hint && <div style={{ marginTop: 6 }}>{hint}</div>}
    </div>
  );
}

export function ErrorState({ message }: { message: string }) {
  return (
    <div className="empty">
      <div className="error-text" style={{ fontSize: 16 }}>
        {message}
      </div>
    </div>
  );
}

export function PageHead({ title, subtitle, actions }: { title: string; subtitle?: string; actions?: ReactNode }) {
  return (
    <div className="page-head spread">
      <div>
        <h1>{title}</h1>
        {subtitle && <div className="muted">{subtitle}</div>}
      </div>
      {actions && <div className="row">{actions}</div>}
    </div>
  );
}

export function fmtTime(iso: string | null): string {
  if (!iso) return "—";
  const d = new Date(iso);
  return d.toLocaleString();
}
