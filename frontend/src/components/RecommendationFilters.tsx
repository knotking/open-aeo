import { useDomains } from "../hooks/useRecommendations";
import type { Effort, Priority, RecommendationFilters as Filters, RecommendationStatus, SignalType, Surface } from "../types";

const SURFACES: Surface[] = ["content", "technical_seo", "structured_data", "entity_optimization"];
const SIGNALS: SignalType[] = ["discoverability", "citation_rate", "authority"];
const STATUSES: RecommendationStatus[] = ["pending", "approved", "dismissed"];
const PRIORITIES: Priority[] = ["critical", "high", "medium", "low"];
const EFFORTS: Effort[] = ["S", "M", "L"];

interface Props {
  filters: Filters;
  onChange: (filters: Filters) => void;
  // Set by callers that already scope this list to one property (e.g. a property
  // workspace's Recommendations tab) — the domain filter would be redundant there.
  hideDomain?: boolean;
}

export function RecommendationFilters({ filters, onChange, hideDomain }: Props) {
  const { data: domains } = useDomains();

  return (
    <div className="filters">
      {!hideDomain && (
        <label>
          Domain
          <select
            value={filters.domain ?? ""}
            onChange={(e) => onChange({ ...filters, domain: e.target.value || undefined })}
          >
            <option value="">All</option>
            {domains?.map((d) => (
              <option key={d} value={d}>
                {d}
              </option>
            ))}
          </select>
        </label>
      )}
      <label>
        Surface
        <select
          value={filters.surface ?? ""}
          onChange={(e) => onChange({ ...filters, surface: (e.target.value || undefined) as Surface })}
        >
          <option value="">All</option>
          {SURFACES.map((s) => (
            <option key={s} value={s}>
              {s.replace("_", " ")}
            </option>
          ))}
        </select>
      </label>
      <label>
        Signal
        <select
          value={filters.signal_type ?? ""}
          onChange={(e) => onChange({ ...filters, signal_type: (e.target.value || undefined) as SignalType })}
        >
          <option value="">All</option>
          {SIGNALS.map((s) => (
            <option key={s} value={s}>
              {s.replace("_", " ")}
            </option>
          ))}
        </select>
      </label>
      <label>
        Priority
        <select
          value={filters.priority ?? ""}
          onChange={(e) => onChange({ ...filters, priority: (e.target.value || undefined) as Priority })}
        >
          <option value="">All</option>
          {PRIORITIES.map((p) => (
            <option key={p} value={p}>
              {p}
            </option>
          ))}
        </select>
      </label>
      <label>
        Effort
        <select
          value={filters.estimated_effort ?? ""}
          onChange={(e) => onChange({ ...filters, estimated_effort: (e.target.value || undefined) as Effort })}
        >
          <option value="">All</option>
          {EFFORTS.map((eff) => (
            <option key={eff} value={eff}>
              {eff}
            </option>
          ))}
        </select>
      </label>
      <div className="status-tabs">
        <button
          className={filters.status === undefined ? "active" : ""}
          onClick={() => onChange({ ...filters, status: undefined })}
        >
          All
        </button>
        {STATUSES.map((s) => (
          <button
            key={s}
            className={filters.status === s ? "active" : ""}
            onClick={() => onChange({ ...filters, status: s })}
          >
            {s}
          </button>
        ))}
      </div>
    </div>
  );
}
