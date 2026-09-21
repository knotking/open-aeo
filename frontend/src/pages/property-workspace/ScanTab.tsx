import { useState } from "react";
import { AuditRunHistory } from "../../components/AuditRunHistory";
import { RunProgress } from "../../components/RunProgress";
import { useAuditModes } from "../../hooks/useAudit";
import { useCreateRun } from "../../hooks/useAuditRuns";
import type { AgentRun, AgentRunCreate, PropertyDetail } from "../../types";

interface Props {
  property: PropertyDetail;
  latestRun: AgentRun | null;
  runs: AgentRun[];
  onNavigateToRecommendations?: () => void;
}

export function ScanTab({ property, latestRun, runs, onNavigateToRecommendations }: Props) {
  const { data: modes } = useAuditModes();
  const createRun = useCreateRun();

  const [form, setForm] = useState<AgentRunCreate>({
    company_name: property.company_name,
    company_domain: property.company_domain,
    competitors: [],
    question_count: 5,
    audit_mode: "quick",
  });

  const isRunning = latestRun?.status === "running";

  function handleRunNow(e: React.FormEvent) {
    e.preventDefault();
    createRun.mutate(form);
  }

  return (
    <div>
      <h3>Run a scan</h3>
      <p className="muted">
        Triggers the 8-stage AEO pipeline plus the Audit Framework's deterministic checklist as one
        combined run, using this property's saved settings (schedule preference and category weights —
        see Settings).
      </p>
      <form className="run-form" onSubmit={handleRunNow}>
        <input
          placeholder="Company name"
          value={form.company_name}
          onChange={(e) => setForm({ ...form, company_name: e.target.value })}
          required
        />
        <input
          placeholder="Competitors (comma separated)"
          value={form.competitors.join(", ")}
          onChange={(e) =>
            setForm({
              ...form,
              competitors: e.target.value
                .split(",")
                .map((c) => c.trim())
                .filter(Boolean),
            })
          }
        />
        <input
          type="number"
          min={1}
          max={20}
          value={form.question_count}
          onChange={(e) => setForm({ ...form, question_count: Number(e.target.value) })}
        />
        <select value={form.audit_mode} onChange={(e) => setForm({ ...form, audit_mode: e.target.value })}>
          {modes?.map((m) => (
            <option key={m.id} value={m.id}>
              Audit: {m.name} ({m.max_pages ?? "all"} pages{m.target_time_seconds ? `, ~${m.target_time_seconds}s` : ""})
            </option>
          ))}
        </select>
        <button type="submit" disabled={createRun.isPending || isRunning}>
          {isRunning ? "Scan running…" : createRun.isPending ? "Starting…" : "Run scan now"}
        </button>
      </form>
      {createRun.error && <p className="error">{(createRun.error as Error).message}</p>}

      {latestRun && (latestRun.status === "running" || latestRun.status === "failed") && (
        <>
          <h3>Current scan status</h3>
          <RunProgress run={latestRun} />
        </>
      )}

      <h3>Run history</h3>
      <AuditRunHistory runs={runs} onNavigateToRecommendations={onNavigateToRecommendations} />
    </div>
  );
}
