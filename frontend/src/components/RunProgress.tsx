import { usePipelineStages } from "../hooks/useAuditRuns";
import type { AgentRun } from "../types";

type StepState = "done" | "active" | "failed" | "pending";

function stepStateFor(index: number, currentIndex: number, status: AgentRun["status"]): StepState {
  if (status === "completed") return "done";
  if (index < currentIndex) return "done";
  if (index === currentIndex) return status === "failed" ? "failed" : "active";
  return "pending";
}

export function RunProgress({ run }: { run: AgentRun }) {
  const { data: stages } = usePipelineStages();

  if (!stages) return null;

  const currentIndex = stages.findIndex((s) => s.key === run.current_stage);
  // currentIndex is -1 before the first stage's event has arrived yet — treat
  // that as "0 stages done" rather than a negative fill.
  const percent = run.status === "completed" ? 100 : Math.round(((Math.max(currentIndex, 0) + 1) / stages.length) * 100);

  return (
    <div className="run-progress">
      <div className="run-progress-bar" role="progressbar" aria-valuenow={percent} aria-valuemin={0} aria-valuemax={100}>
        <div className={`run-progress-bar-fill ${run.status === "failed" ? "run-progress-bar-fill-failed" : ""}`} style={{ width: `${percent}%` }} />
      </div>
      <p className="run-progress-label muted">
        {run.status === "failed"
          ? "Failed"
          : currentIndex >= 0
            ? `Stage ${currentIndex + 1} of ${stages.length}: ${stages[currentIndex].label}`
            : "Starting…"}
      </p>
      <ol>
        {stages.map((stage, i) => {
          const state = stepStateFor(i, currentIndex, run.status);
          return (
            <li key={stage.key} className={`step step-${state}`}>
              <span className="step-marker" aria-hidden="true" />
              <span className="step-label">{stage.label}</span>
            </li>
          );
        })}
      </ol>
      {run.status === "failed" && <p className="error">Failed: {run.error}</p>}
    </div>
  );
}
