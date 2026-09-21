import { useState } from "react";
import { useRecommendations } from "../hooks/useRecommendations";
import type { Priority, Recommendation, RecommendationFilters as Filters } from "../types";
import { RecommendationCard } from "./RecommendationCard";
import { RecommendationFilters } from "./RecommendationFilters";

interface Props {
  // Pins the list to one property's domain and hides the domain dropdown — used by
  // a property workspace's Recommendations tab. Omitted for a team-wide list.
  fixedDomain?: string;
}

const PRIORITY_RANK: Record<Priority, number> = { critical: 0, high: 1, medium: 2, low: 3 };

// Commercially-sized ordering, not just severity: within a priority tier, a
// recommendation whose gap shows up in more of this scan's buyer questions sorts
// first. Missing reach (older recommendations, or the audit framework's own
// checklist-derived ones) sorts last within its tier rather than first/last
// overall, so it doesn't skew above or below reach-scored items in other tiers.
function sortRecommendations(recs: Recommendation[]): Recommendation[] {
  return [...recs].sort((a, b) => {
    const priorityDiff = PRIORITY_RANK[a.priority] - PRIORITY_RANK[b.priority];
    if (priorityDiff !== 0) return priorityDiff;
    const aGap = a.evidence?.reach?.gap_count ?? -1;
    const bGap = b.evidence?.reach?.gap_count ?? -1;
    return bGap - aGap;
  });
}

export function RecommendationsBoard({ fixedDomain }: Props) {
  const [filters, setFilters] = useState<Filters>(fixedDomain ? { domain: fixedDomain } : {});
  const { data: recommendations, isLoading, error } = useRecommendations(filters);
  const sorted = recommendations ? sortRecommendations(recommendations) : recommendations;

  return (
    <div>
      <RecommendationFilters filters={filters} onChange={setFilters} hideDomain={!!fixedDomain} />

      {isLoading && <p className="muted">Loading recommendations…</p>}
      {error && <p className="error">Failed to load recommendations: {(error as Error).message}</p>}
      {sorted && sorted.length === 0 && <p className="muted">No recommendations match these filters.</p>}

      <div className="rec-list">
        {sorted?.map((rec) => <RecommendationCard key={rec.id} recommendation={rec} />)}
      </div>
    </div>
  );
}
