import { useInfiniteQuery } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";

import { runs } from "@/api/resources";
import type { RunState } from "@/api/types";
import { EmptyState, ErrorState, Loading, PageHead, StateBadge, fmtTime } from "@/ui/common";

const STATES: (RunState | "all")[] = ["all", "running", "succeeded", "failed", "canceled", "pending"];

export function RunListPage() {
  const navigate = useNavigate();
  const [filter, setFilter] = useState<RunState | "all">("all");

  const q = useInfiniteQuery({
    queryKey: ["runs"],
    queryFn: ({ pageParam }) => runs.list(pageParam),
    initialPageParam: null as string | null,
    getNextPageParam: (last) => last.next_cursor,
  });

  const allRuns = useMemo(() => q.data?.pages.flatMap((p) => p.data) ?? [], [q.data]);
  const shown = filter === "all" ? allRuns : allRuns.filter((r) => r.state === filter);

  return (
    <>
      <PageHead
        title="Runs"
        subtitle="Execution history. Open a run to watch it live."
        actions={
          <select value={filter} onChange={(e) => setFilter(e.target.value as RunState | "all")}>
            {STATES.map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </select>
        }
      />

      {q.isLoading ? (
        <Loading />
      ) : q.isError ? (
        <ErrorState message="Could not load runs." />
      ) : shown.length === 0 ? (
        <EmptyState title="No runs" hint="Trigger a workflow to see runs here." />
      ) : (
        <div className="card">
          <table>
            <thead>
              <tr>
                <th>Run</th>
                <th>State</th>
                <th>Trigger</th>
                <th>Started</th>
                <th>Finished</th>
              </tr>
            </thead>
            <tbody>
              {shown.map((r) => (
                <tr key={r.id} className="clickable" onClick={() => navigate(`/runs/${r.id}`)}>
                  <td className="mono">{r.id.slice(0, 8)}</td>
                  <td>
                    <StateBadge state={r.state} />
                  </td>
                  <td>{r.trigger}</td>
                  <td className="muted">{fmtTime(r.started_at)}</td>
                  <td className="muted">{fmtTime(r.finished_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {q.hasNextPage && (
        <div style={{ marginTop: 16, textAlign: "center" }}>
          <button onClick={() => void q.fetchNextPage()} disabled={q.isFetchingNextPage}>
            {q.isFetchingNextPage ? "Loading…" : "Load more"}
          </button>
        </div>
      )}
    </>
  );
}
