import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";

import { runs, workflows } from "@/api/resources";
import type { Graph } from "@/api/types";
import { DragCanvas } from "@/editor/DragCanvas";
import { FormAuthoring } from "@/editor/FormAuthoring";
import { SchedulesPanel } from "@/editor/SchedulesPanel";
import { useGraphDraft } from "@/editor/useGraphDraft";
import { ErrorState, Loading, PageHead } from "@/ui/common";
import { useToast } from "@/ui/Toast";

type Tab = "canvas" | "form" | "schedules";

export function WorkflowEditorPage() {
  const { id = "" } = useParams();
  const qc = useQueryClient();
  const navigate = useNavigate();
  const toast = useToast();
  const [tab, setTab] = useState<Tab>("form");
  const [loadedInto, setLoadedInto] = useState<string | null>(null);

  const wf = useQuery({ queryKey: ["workflow", id], queryFn: () => workflows.get(id) });
  const versions = useQuery({
    queryKey: ["versions", id],
    queryFn: () => workflows.listVersions(id),
  });

  const draft = useGraphDraft();

  // seed the draft from the latest version once, when versions first load
  const latest = versions.data?.data.at(-1);
  useEffect(() => {
    if (latest && loadedInto !== latest.id) {
      draft.setGraph(latest.graph);
      setLoadedInto(latest.id);
    }
  }, [latest, loadedInto, draft]);

  const save = useMutation({
    mutationFn: (graph: Graph) => workflows.createVersion(id, graph),
    onSuccess: () => {
      toast.push("Version saved", "ok");
      void qc.invalidateQueries({ queryKey: ["versions", id] });
      void qc.invalidateQueries({ queryKey: ["workflow", id] });
    },
  });

  const trigger = useMutation({
    mutationFn: () => runs.trigger(id),
    onSuccess: (run) => {
      void qc.invalidateQueries({ queryKey: ["runs"] });
      navigate(`/runs/${run.id}`);
    },
  });

  if (wf.isLoading) return <Loading />;
  if (wf.isError || !wf.data) return <ErrorState message="Workflow not found." />;

  return (
    <>
      <PageHead
        title={wf.data.name}
        subtitle={
          versions.data
            ? `${versions.data.data.length} version(s)` +
              (wf.data.current_version_id ? " · current set" : " · no current version")
            : undefined
        }
        actions={
          <>
            <button
              className="primary"
              disabled={!draft.isValid || save.isPending}
              onClick={() => save.mutate(draft.graph)}
              title={draft.isValid ? "Mint a new version" : "Fix validation errors first"}
            >
              Save version
            </button>
            <button
              disabled={!wf.data.current_version_id || trigger.isPending}
              onClick={() => trigger.mutate()}
              title={wf.data.current_version_id ? "Run the current version" : "Save a version first"}
            >
              Run
            </button>
          </>
        }
      />

      <div className="row" style={{ marginBottom: 16 }}>
        <button className={tab === "form" ? "primary" : ""} onClick={() => setTab("form")}>
          Form
        </button>
        <button className={tab === "canvas" ? "primary" : ""} onClick={() => setTab("canvas")}>
          Canvas
        </button>
        <button className={tab === "schedules" ? "primary" : ""} onClick={() => setTab("schedules")}>
          Schedules
        </button>
      </div>

      {tab !== "schedules" && draft.errors.length > 0 && (
        <div className="card" style={{ marginBottom: 16, borderColor: "var(--danger)" }}>
          <strong className="error-text">Graph not valid</strong>
          <ul style={{ margin: "8px 0 0", paddingLeft: 18 }}>
            {draft.errors.map((e, i) => (
              <li key={i} className="error-text">
                <span className="mono">{e.locator}</span>: {e.message}
              </li>
            ))}
          </ul>
        </div>
      )}

      {tab === "form" && <FormAuthoring draft={draft} />}
      {tab === "canvas" && <DragCanvas draft={draft} />}
      {tab === "schedules" && <SchedulesPanel workflowId={id} />}
    </>
  );
}
