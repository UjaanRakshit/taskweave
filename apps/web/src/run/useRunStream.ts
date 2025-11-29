// Subscribe to a run's live state over the WebSocket. On connect the server
// sends a full snapshot, then deltas; we merge both into one task-state map. On
// disconnect (and the run not finished) we reconnect, which re-syncs via a fresh
// snapshot, so nothing is lost.

import { useEffect, useRef, useState } from "react";

import type { RunState, TaskState, WsMessage } from "@/api/types";

export interface RunStreamTask {
  id: string;
  node_key: string;
  type: string;
  state: TaskState;
  attempts_count: number;
}

export interface RunStreamState {
  connected: boolean;
  runState: RunState | null;
  tasks: Record<string, RunStreamTask>; // keyed by node_key
}

const TERMINAL: RunState[] = ["succeeded", "failed", "canceled"];

function wsUrl(runId: string): string {
  const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
  return `${proto}//${window.location.host}/ws/runs/${runId}`;
}

export function useRunStream(runId: string): RunStreamState {
  const [state, setState] = useState<RunStreamState>({
    connected: false,
    runState: null,
    tasks: {},
  });
  const closedByUs = useRef(false);
  const runStateRef = useRef<RunState | null>(null);

  useEffect(() => {
    closedByUs.current = false;
    let socket: WebSocket | null = null;
    let retry: ReturnType<typeof setTimeout> | null = null;

    const connect = () => {
      socket = new WebSocket(wsUrl(runId));

      socket.onopen = () => setState((s) => ({ ...s, connected: true }));

      socket.onmessage = (ev) => {
        const msg = JSON.parse(ev.data as string) as WsMessage;
        setState((prev) => {
          if (msg.type === "snapshot") {
            const tasks: Record<string, RunStreamTask> = {};
            for (const t of msg.tasks) tasks[t.node_key] = { ...t };
            runStateRef.current = msg.run.state;
            return { connected: true, runState: msg.run.state, tasks };
          }
          if (msg.type === "task.updated") {
            const existing = prev.tasks[msg.task.node_key];
            return {
              ...prev,
              tasks: {
                ...prev.tasks,
                [msg.task.node_key]: {
                  id: msg.task.id,
                  node_key: msg.task.node_key,
                  type: existing?.type ?? "",
                  state: msg.task.state,
                  attempts_count: msg.task.attempts_count,
                },
              },
            };
          }
          // run.updated
          runStateRef.current = msg.run.state;
          return { ...prev, runState: msg.run.state };
        });
      };

      socket.onclose = () => {
        setState((s) => ({ ...s, connected: false }));
        // reconnect (re-syncs from snapshot) unless we closed it or the run ended
        if (!closedByUs.current && !TERMINAL.includes(runStateRef.current ?? ("" as RunState))) {
          retry = setTimeout(connect, 1000);
        }
      };
    };

    connect();

    return () => {
      closedByUs.current = true;
      if (retry) clearTimeout(retry);
      socket?.close();
    };
  }, [runId]);

  return state;
}
