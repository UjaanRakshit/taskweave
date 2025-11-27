// Cron schedule management for one workflow: create, pause/resume, delete.

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { schedules } from "@/api/resources";
import { EmptyState, Loading, fmtTime } from "@/ui/common";

const COMMON_TZ = ["UTC", "America/New_York", "America/Los_Angeles", "Europe/London", "Asia/Kolkata"];

export function SchedulesPanel({ workflowId }: { workflowId: string }) {
  const qc = useQueryClient();
  const key = ["schedules", workflowId];
  const [cron, setCron] = useState("0 * * * *");
  const [tz, setTz] = useState("UTC");

  const q = useQuery({ queryKey: key, queryFn: () => schedules.listForWorkflow(workflowId) });
  const invalidate = () => qc.invalidateQueries({ queryKey: key });

  const create = useMutation({
    mutationFn: () => schedules.create(workflowId, cron.trim(), tz),
    onSuccess: () => void invalidate(),
  });
  const toggle = useMutation({
    mutationFn: (s: { id: string; enabled: boolean }) =>
      schedules.update(s.id, { enabled: !s.enabled }),
    onSuccess: () => void invalidate(),
  });
  const remove = useMutation({
    mutationFn: (id: string) => schedules.remove(id),
    onSuccess: () => void invalidate(),
  });

  return (
    <div className="stack">
      <div className="card">
        <strong>Add schedule</strong>
        <div className="row" style={{ marginTop: 10 }}>
          <input
            placeholder="cron (m h dom mon dow)"
            value={cron}
            onChange={(e) => setCron(e.target.value)}
            aria-label="cron expression"
          />
          <select value={tz} onChange={(e) => setTz(e.target.value)} aria-label="timezone">
            {COMMON_TZ.map((z) => (
              <option key={z}>{z}</option>
            ))}
          </select>
          <button className="primary" onClick={() => create.mutate()} disabled={!cron.trim()}>
            Add
          </button>
        </div>
        <div className="muted" style={{ marginTop: 8 }}>
          Standard 5-field cron. The schedule fires the workflow's current version.
        </div>
      </div>

      {q.isLoading ? (
        <Loading />
      ) : q.data && q.data.data.length === 0 ? (
        <EmptyState title="No schedules" hint="Add one above to run on a cron." />
      ) : (
        <div className="card">
          <table>
            <thead>
              <tr>
                <th>Cron</th>
                <th>TZ</th>
                <th>Next fire</th>
                <th>State</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {q.data?.data.map((s) => (
                <tr key={s.id}>
                  <td className="mono">{s.cron}</td>
                  <td>{s.timezone}</td>
                  <td className="muted">{fmtTime(s.next_fire_at)}</td>
                  <td>{s.enabled ? "enabled" : "paused"}</td>
                  <td className="row" style={{ borderBottom: "none" }}>
                    <button onClick={() => toggle.mutate({ id: s.id, enabled: s.enabled })}>
                      {s.enabled ? "pause" : "resume"}
                    </button>
                    <button className="danger ghost" onClick={() => remove.mutate(s.id)}>
                      delete
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
