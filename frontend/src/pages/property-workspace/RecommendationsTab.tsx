import { AuditRecommendationCard } from "../../components/AuditRecommendationCard";
import { NeedsAttentionList } from "../../components/NeedsAttentionList";
import { BarChart } from "../../components/charts/BarChart";
import type { BarDatum } from "../../components/charts/BarChart";
import { RecommendationsBoard } from "../../components/RecommendationsBoard";
import { useRecommendations } from "../../hooks/useRecommendations";
import { usePropertyOverview } from "../../hooks/useProperties";
import type { PropertyDetail } from "../../types";

const PRIORITY_ORDER = ["critical", "high", "medium", "low"] as const;

export function RecommendationsTab({ property }: { property: PropertyDetail }) {
  const { data: recommendations } = useRecommendations({ domain: property.company_domain });
  const { data: overview } = usePropertyOverview(property.public_id);
  const recs = recommendations ?? [];
  const latestAudit = overview?.latest_audit;

  const approved = recs.filter((r) => r.status === "approved").length;
  const dismissed = recs.filter((r) => r.status === "dismissed").length;
  const pending = recs.filter((r) => r.status === "pending").length;

  const statusData: BarDatum[] = [
    { key: "pending", label: "pending", value: pending, color: "var(--series-4)" },
    { key: "approved", label: "approved", value: approved, color: "var(--series-2)" },
    { key: "dismissed", label: "dismissed", value: dismissed, color: "var(--muted)" },
  ];

  const surfaceCounts = new Map<string, number>();
  for (const r of recs) surfaceCounts.set(r.surface, (surfaceCounts.get(r.surface) ?? 0) + 1);
  const surfaceData: BarDatum[] = Array.from(surfaceCounts.entries())
    .map(([key, value]) => ({ key, label: key, value, color: "var(--series-1)" }))
    .sort((a, b) => b.value - a.value);

  const priorityData: BarDatum[] = PRIORITY_ORDER.map((key) => ({
    key,
    label: key,
    value: recs.filter((r) => r.priority === key).length,
    color: "var(--series-1)",
  }));

  return (
    <div>
      <h3>Backlog</h3>
      <div className="charts-row">
        <BarChart title="Backlog by status" data={statusData} />
        <BarChart title="Backlog by surface" data={surfaceData} />
        <BarChart title="Backlog by priority" data={priorityData} />
      </div>
      <RecommendationsBoard fixedDomain={property.company_domain} />

      {overview && <NeedsAttentionList buckets={overview.needs_attention} />}

      {latestAudit && latestAudit.recommendations.length > 0 && (
        <>
          <h3>From the latest scan</h3>
          <p className="muted">
            {new Date(latestAudit.created_at).toLocaleString()} — overall score{" "}
            {latestAudit.overall_score.toFixed(0)} ({latestAudit.overall_verdict.replace(/_/g, " ")}). These are
            read-only findings from that one scan, not individually tracked — approve/dismiss the AEO Agent's
            backlog above to act on them.
          </p>
          <div className="audit-rec-list">
            {latestAudit.recommendations.map((rec) => (
              <AuditRecommendationCard key={rec.check_id} rec={rec} />
            ))}
          </div>
        </>
      )}
    </div>
  );
}
