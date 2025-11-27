// Shared mapping from a run/task state to its display color (CSS var).

const STATE_VARS: Record<string, string> = {
  pending: "--st-pending",
  ready: "--st-ready",
  running: "--st-running",
  waiting: "--st-waiting",
  retrying: "--st-retrying",
  succeeded: "--st-succeeded",
  failed: "--st-failed",
  skipped: "--st-skipped",
  canceled: "--st-canceled",
};

export function stateColor(state: string): string {
  const v = STATE_VARS[state] ?? "--st-pending";
  return `var(${v})`;
}
