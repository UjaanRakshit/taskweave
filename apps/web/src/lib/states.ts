// Maps a run/task state to its functional color token. The token set defines
// seven states; the app's `ready` (queued, not yet executing) reads as pending,
// and `canceled` reads as skipped (terminal, non-success). Run-state color is
// one of only two places color appears in the UI (the other is the accent).

const STATE_VARS: Record<string, string> = {
  pending: "--tw-state-pending",
  ready: "--tw-state-pending",
  running: "--tw-state-running",
  waiting: "--tw-state-waiting",
  retrying: "--tw-state-retrying",
  succeeded: "--tw-state-succeeded",
  failed: "--tw-state-failed",
  skipped: "--tw-state-skipped",
  canceled: "--tw-state-skipped",
};

export function stateColor(state: string): string {
  const v = STATE_VARS[state] ?? "--tw-state-pending";
  return `var(${v})`;
}

// A calm translucent tint of the state color, for badge/pill backgrounds that
// read in both themes.
export function stateTint(state: string): string {
  return `color-mix(in srgb, ${stateColor(state)} 16%, transparent)`;
}
