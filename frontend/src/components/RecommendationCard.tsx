import { useState } from "react";
import { usePatchRecommendation } from "../hooks/useRecommendations";
import type { Priority, Recommendation } from "../types";
import { RecommendationHistory } from "./RecommendationHistory";

const PRIORITIES: Priority[] = ["critical", "high", "medium", "low"];

export function RecommendationCard({ recommendation }: { recommendation: Recommendation }) {
  const [expanded, setExpanded] = useState(false);
  const patch = usePatchRecommendation();
  const reach = recommendation.evidence?.reach;

  return (
    <div className={`card rec-card status-${recommendation.status}`}>
      <div className="rec-header">
        <span className="rec-domain">{recommendation.company_domain}</span>
        <span className="rec-surface">{recommendation.surface.replace("_", " ")}</span>
        <span className="rec-signal">{recommendation.signal_type.replace("_", " ")}</span>
        <span className={`rec-priority priority-${recommendation.priority}`}>{recommendation.priority}</span>
        <span className="rec-effort">effort: {recommendation.estimated_effort}</span>
        <span className={`rec-status status-badge-${recommendation.status}`}>{recommendation.status}</span>
        {reach && (
          <span className="rec-reach" title="Buyer questions from this scan where this gap showed up">
            affects {reach.gap_count}/{reach.total_count} questions
          </span>
        )}
      </div>
      <h3>{recommendation.title}</h3>
      <p>{recommendation.description}</p>
      <p className="rationale">
        <strong>Why:</strong> {recommendation.rationale}
      </p>

      <div className="rec-actions">
        <button
          disabled={recommendation.status === "approved" || patch.isPending}
          onClick={() => patch.mutate({ id: recommendation.id, patch: { status: "approved" } })}
        >
          Approve
        </button>
        <button
          disabled={recommendation.status === "dismissed" || patch.isPending}
          onClick={() => patch.mutate({ id: recommendation.id, patch: { status: "dismissed" } })}
        >
          Dismiss
        </button>
        <select
          value={recommendation.priority}
          disabled={patch.isPending}
          onChange={(e) =>
            patch.mutate({ id: recommendation.id, patch: { priority: e.target.value as Priority } })
          }
        >
          {PRIORITIES.map((p) => (
            <option key={p} value={p}>
              {p}
            </option>
          ))}
        </select>
        <button className="link" onClick={() => setExpanded((v) => !v)}>
          {expanded ? "Hide history" : "Show history"}
        </button>
      </div>

      {expanded && <RecommendationHistory recommendationId={recommendation.id} />}
    </div>
  );
}
