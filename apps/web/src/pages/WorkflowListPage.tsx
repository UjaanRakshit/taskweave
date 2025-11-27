import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useNavigate } from "react-router-dom";

import { workflows } from "@/api/resources";
import { EmptyState, ErrorState, Loading, PageHead, fmtTime } from "@/ui/common";

export function WorkflowListPage() {
  const qc = useQueryClient();
  const navigate = useNavigate();
  const [name, setName] = useState("");

  const q = useQuery({ queryKey: ["workflows"], queryFn: () => workflows.list() });

  const create = useMutation({
    mutationFn: () => workflows.create(name.trim()),
    onSuccess: (wf) => {
      setName("");
      void qc.invalidateQueries({ queryKey: ["workflows"] });
      navigate(`/workflows/${wf.id}`);
    },
  });

  return (
    <>
      <PageHead title="Workflows" subtitle="Author DAGs of tasks and run them." />

      <div className="card" style={{ marginBottom: 20 }}>
        <form
          className="row"
          onSubmit={(e) => {
            e.preventDefault();
            if (name.trim()) create.mutate();
          }}
        >
          <input
            placeholder="New workflow name"
            value={name}
            onChange={(e) => setName(e.target.value)}
            aria-label="New workflow name"
          />
          <button className="primary" type="submit" disabled={!name.trim() || create.isPending}>
            Create
          </button>
        </form>
      </div>

      {q.isLoading ? (
        <Loading />
      ) : q.isError ? (
        <ErrorState message="Could not load workflows." />
      ) : q.data && q.data.data.length === 0 ? (
        <EmptyState title="No workflows yet" hint="Create one above to get started." />
      ) : (
        <div className="card">
          <table>
            <thead>
              <tr>
                <th>Name</th>
                <th>Current version</th>
                <th>Updated</th>
              </tr>
            </thead>
            <tbody>
              {q.data?.data.map((wf) => (
                <tr
                  key={wf.id}
                  className="clickable"
                  onClick={() => navigate(`/workflows/${wf.id}`)}
                >
                  <td>{wf.name}</td>
                  <td className="mono">{wf.current_version_id ? "set" : "—"}</td>
                  <td className="muted">{fmtTime(wf.updated_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}
