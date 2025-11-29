import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useParams } from "react-router-dom";

import { request } from "@/api/client";
import { runs } from "@/api/resources";
import type { Graph, RunState, WorkflowVersion } from "@/api/types";
import { LiveRunCanvas } from "@/run/LiveRunCanvas";
import { useRunStream } from "@/run/useRunStream";
import { ErrorState, Loading, PageHead, StateBadge, fmtTime } from "@/ui/common";

const TERMINAL: RunState[] = ["succeeded", "failed", "canceled"];

export function RunDetailPage() {
  const { id = "" } = useParams();
  const qc = useQueryClient();

  const run = useQuery({ queryKey: ["run", id], queryFn: () => runs.get(id) });
  // the run's graph comes from its pinned version
  const version = useQuery({
    queryKey: ["version", run.data?.version_id],
    enabled: !!run.data?.version_id,
    queryFn: () => request<WorkflowVersion>(`/api/v1/workflows/${run.data!.workflow_id}/versions/${run.data!.version_id}`),
  });
  const audit = useQuery({ queryKey: ["audit", id], queryFn: () => runs.audit(id) });

  const stream = useRunStream(id);

  const cancel = useMutation({
    mutationFn: () => runs.cancel(id),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["run", id] });
      void qc.invalidateQueries({ queryKey: ["audit", id] });
    },
  });

  if (run.isLoading) return <Loading />;
  if (run.isError || !run.data) return <ErrorState message="Run not found." />;

  const liveState = stream.runState ?? run.data.state;
  const graph: Graph = version.data?.graph ?? { nodes: [], edges: [] };
  const isTerminal = TERMINAL.includes(liveState);

  return (
    <>
      <PageHead
        title={`Run ${id.slice(0, 8)}`}
        subtitle={stream.connected ? "● live" : "○ reconnecting…"}
        actions={
          <>
            <StateBadge state={liveState} />
            <button
              className="danger"
              disabled={isTerminal || cancel.isPending}
              onClick={() => cancel.mutate()}
            >
              Cancel
            </button>
          </>
        }
      />

      {version.isLoading ? (
        <Loading label="Loading graph" />
      ) : (
        <LiveRunCanvas graph={graph} tasks={stream.tasks} />
      )}

      <div style={{ height: 20 }} />

      <div className="card" style={{ marginBottom: 20 }}>
        <strong>Tasks</strong>
        <table style={{ marginTop: 10 }}>
          <thead>
            <tr>
              <th>Node</th>
              <th>Type</th>
              <th>State</th>
              <th>Attempts</th>
            </tr>
          </thead>
          <tbody>
            {graph.nodes.map((n) => {
              const t = stream.tasks[n.key];
              return (
                <tr key={n.key}>
                  <td className="mono">{n.key}</td>
                  <td>{n.type}</td>
                  <td>
                    <StateBadge state={t?.state ?? "pending"} />
                  </td>
                  <td>{t?.attempts_count ?? 0}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      <div className="card">
        <strong>Audit timeline</strong>
        {audit.isLoading ? (
          <Loading />
        ) : audit.data && audit.data.data.length === 0 ? (
          <div className="muted" style={{ marginTop: 10 }}>
            No attempts recorded yet.
          </div>
        ) : (
          <table style={{ marginTop: 10 }}>
            <thead>
              <tr>
                <th>Attempt</th>
                <th>State</th>
                <th>Worker</th>
                <th>Started</th>
                <th>Finished</th>
                <th>Error</th>
              </tr>
            </thead>
            <tbody>
              {audit.data?.data.map((a) => (
                <tr key={a.id}>
                  <td className="mono">#{a.attempt_no}</td>
                  <td>
                    <StateBadge state={a.state} />
                  </td>
                  <td className="mono">{a.worker_id ?? "—"}</td>
                  <td className="muted">{fmtTime(a.started_at)}</td>
                  <td className="muted">{fmtTime(a.finished_at)}</td>
                  <td className="mono error-text">
                    {a.error ? JSON.stringify(a.error).slice(0, 60) : "—"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </>
  );
}
