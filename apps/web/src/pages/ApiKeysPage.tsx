import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { apiKeys } from "@/api/resources";
import type { ApiKeyCreated } from "@/api/types";
import { EmptyState, ErrorState, Loading, PageHead, fmtTime } from "@/ui/common";
import { useToast } from "@/ui/Toast";

export function ApiKeysPage() {
  const qc = useQueryClient();
  const toast = useToast();
  const [name, setName] = useState("");
  const [revealed, setRevealed] = useState<ApiKeyCreated | null>(null);

  const q = useQuery({ queryKey: ["api-keys"], queryFn: () => apiKeys.list() });

  const create = useMutation({
    mutationFn: () => apiKeys.create(name.trim()),
    onSuccess: (key) => {
      setName("");
      setRevealed(key);
      void qc.invalidateQueries({ queryKey: ["api-keys"] });
    },
  });
  const revoke = useMutation({
    mutationFn: (id: string) => apiKeys.revoke(id),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["api-keys"] }),
  });

  return (
    <>
      <PageHead title="API Keys" subtitle="Programmatic access. The secret is shown once." />

      <div className="card" style={{ marginBottom: 20 }}>
        <form
          className="row"
          onSubmit={(e) => {
            e.preventDefault();
            if (name.trim()) create.mutate();
          }}
        >
          <input
            placeholder="Key name (e.g. ci-deploy)"
            value={name}
            onChange={(e) => setName(e.target.value)}
            aria-label="key name"
          />
          <button className="primary" type="submit" disabled={!name.trim() || create.isPending}>
            Create key
          </button>
        </form>

        {revealed && (
          <div
            className="card"
            style={{ marginTop: 14, borderColor: "var(--warn)", background: "var(--surface-2)" }}
          >
            <div className="spread">
              <strong>Copy your secret now — it won't be shown again.</strong>
              <button
                className="ghost"
                onClick={() => {
                  void navigator.clipboard?.writeText(revealed.secret);
                  toast.push("Secret copied", "ok");
                }}
              >
                copy
              </button>
            </div>
            <div className="mono" style={{ marginTop: 8, wordBreak: "break-all" }}>
              {revealed.secret}
            </div>
            <button className="ghost" style={{ marginTop: 8 }} onClick={() => setRevealed(null)}>
              done
            </button>
          </div>
        )}
      </div>

      {q.isLoading ? (
        <Loading />
      ) : q.isError ? (
        <ErrorState message="Could not load API keys." />
      ) : q.data && q.data.data.length === 0 ? (
        <EmptyState title="No API keys" hint="Create one above for programmatic access." />
      ) : (
        <div className="card">
          <table>
            <thead>
              <tr>
                <th>Name</th>
                <th>Prefix</th>
                <th>Created</th>
                <th>Last used</th>
                <th>State</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {q.data?.data.map((k) => (
                <tr key={k.id}>
                  <td>{k.name}</td>
                  <td className="mono">{k.prefix}…</td>
                  <td className="muted">{fmtTime(k.created_at)}</td>
                  <td className="muted">{fmtTime(k.last_used_at)}</td>
                  <td>{k.revoked_at ? "revoked" : "active"}</td>
                  <td>
                    {!k.revoked_at && (
                      <button className="danger ghost" onClick={() => revoke.mutate(k.id)}>
                        revoke
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}
