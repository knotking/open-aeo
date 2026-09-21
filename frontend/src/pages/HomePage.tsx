import { NeedsAttentionList } from "../components/NeedsAttentionList";
import { OverviewInsight } from "../components/OverviewInsight";
import { ScoreGauge } from "../components/charts/ScoreGauge";
import { useHomeOverview } from "../hooks/useHome";
import type { WorkspaceTab } from "./PropertyWorkspacePage";
import { timelineSummary } from "../timelineFormat";
import type { AttentionPreview, AuditVerdict, VerdictDistribution } from "../types";

const DISTRIBUTION_ORDER: { key: keyof VerdictDistribution; label: string; verdictClass: string }[] = [
  { key: "pass_excellent", label: "Excellent", verdictClass: "verdict-pass_excellent" },
  { key: "pass_good", label: "Good", verdictClass: "verdict-pass_good" },
  { key: "warning", label: "Warning", verdictClass: "verdict-warning" },
  { key: "fail", label: "Fail", verdictClass: "verdict-fail" },
  { key: "critical", label: "Critical", verdictClass: "verdict-critical" },
  { key: "not_yet_audited", label: "Not audited", verdictClass: "verdict-not_assessed" },
];

interface Props {
  onSelectProperty?: (publicId: string, tab?: WorkspaceTab) => void;
}

export function HomePage({ onSelectProperty }: Props) {
  const { data: overview, isLoading, error } = useHomeOverview();

  return (
    <section>
      <div className="home-header">
        <div>
          <h2>Home</h2>
          <p className="muted">
            {overview
              ? `Across ${overview.property_count} ${overview.property_count === 1 ? "property" : "properties"} you can see.`
              : "Every property you can see, rolled up in one place."}
          </p>
        </div>
      </div>

      {isLoading && <p className="muted">Loading overview…</p>}
      {error && <p className="error">Failed to load overview: {(error as Error).message}</p>}

      {overview && overview.property_count === 0 && (
        <p className="muted">No properties yet — head to Project Setup to onboard your first domain.</p>
      )}

      {overview && overview.property_count > 0 && (
        <>
          <div className="overview-summary">
            <ScoreGauge
              score={overview.average_score ?? 0}
              verdict={(overview.average_verdict ?? "not_assessed") as AuditVerdict}
              label={overview.average_score === null ? "No audits yet" : undefined}
            />
            <div className="distribution-pills">
              {DISTRIBUTION_ORDER.map(({ key, label, verdictClass }) => (
                <div className={`distribution-pill ${verdictClass}`} key={key}>
                  <span className="distribution-pill-count">{overview.verdict_distribution[key]}</span>
                  <span className="distribution-pill-label">{label}</span>
                </div>
              ))}
            </div>
          </div>

          <OverviewInsight
            insight={overview.insight}
            onViewRecommendations={
              overview.insight?.focus_property_public_id
                ? () => onSelectProperty?.(overview.insight!.focus_property_public_id!, "recommendations")
                : undefined
            }
          />

          <div className="overview-columns">
            <NeedsAttentionList
              buckets={overview.needs_attention}
              onSelectPreview={(item: AttentionPreview) =>
                item.property_public_id && onSelectProperty?.(item.property_public_id, "recommendations")
              }
            />
            <div className="overview-recent-runs">
              <h3>Recent activity</h3>
              {overview.recent_activity.length === 0 && <p className="muted">No runs yet.</p>}
              <ul className="timeline-list">
                {overview.recent_activity.map((entry) => (
                  <li className="card timeline-entry" key={`${entry.property_public_id}-${entry.kind}-${entry.id}`}>
                    <div>
                      <div className="timeline-kind">
                        {entry.company_domain} · {entry.kind === "aeo_run" ? "AEO Agent" : "Audit Framework"}
                      </div>
                      {timelineSummary(entry)}
                    </div>
                    <span className="timeline-when">{new Date(entry.timestamp).toLocaleString()}</span>
                  </li>
                ))}
              </ul>
            </div>
          </div>

          <h3>Properties</h3>
          <div className="home-property-strip">
            {overview.properties.map((p) => (
              <div
                className="home-property-chip"
                key={p.public_id}
                onClick={() => onSelectProperty?.(p.public_id)}
                tabIndex={0}
                role="button"
              >
                <span className="home-property-domain">{p.company_domain}</span>
                <span className={`home-property-score verdict-${p.latest_verdict ?? "not_assessed"}`}>
                  {p.latest_score !== null ? p.latest_score.toFixed(0) : "—"}
                </span>
              </div>
            ))}
          </div>
        </>
      )}
    </section>
  );
}
