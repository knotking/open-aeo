import { agentRunReportPath } from "../api/client";
import type { AgentRun } from "../types";
import { ReportButton } from "./ReportButton";
import { ShareButton } from "./ShareButton";

interface Props {
  runs: AgentRun[];
  // Report generation lives here, per scan — the one place it's reachable from
  // (see PropertyWorkspacePage.tsx / AnalysisTab.tsx, which deliberately don't
  // duplicate it). A completed run's other output is its recommendations, so
  // each row links there too.
  onNavigateToRecommendations?: () => void;
}

export function AuditRunHistory({ runs, onNavigateToRecommendations }: Props) {
  if (runs.length === 0) {
    return <p className="muted">No audit runs yet.</p>;
  }

  return (
    <table className="run-table">
      <thead>
        <tr>
          <th>ID</th>
          <th>Trigger</th>
          <th>Status</th>
          <th>Company</th>
          <th>Started</th>
          <th />
        </tr>
      </thead>
      <tbody>
        {runs.map((run) => (
          <tr key={run.id} className={`run-status-${run.status}`}>
            <td>{run.id}</td>
            <td>{run.trigger}</td>
            <td>{run.status}</td>
            <td>{run.company_name}</td>
            <td>{new Date(run.started_at).toLocaleString()}</td>
            <td>
              {run.status === "completed" && (
                <span style={{ display: "flex", alignItems: "center", gap: 8 }}>
                  {onNavigateToRecommendations && (
                    <button className="link" type="button" onClick={onNavigateToRecommendations}>
                      Recommendations
                    </button>
                  )}
                  <ReportButton path={agentRunReportPath(run.id)} label="Report" />
                  <ShareButton runId={run.id} />
                </span>
              )}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
