import type { AttentionBucket, AttentionPreview, AttentionPriority } from "../types";

const PRIORITIES: { key: AttentionPriority; label: string; verdictClass: string }[] = [
  { key: "critical", label: "Critical", verdictClass: "verdict-critical" },
  { key: "high", label: "High", verdictClass: "verdict-fail" },
  { key: "medium", label: "Medium", verdictClass: "verdict-warning" },
  { key: "low", label: "Low", verdictClass: "verdict-not_assessed" },
];

interface Props {
  buckets: Record<AttentionPriority, AttentionBucket>;
  onViewRecommendations?: () => void;
  // Set by the Home dashboard, whose previews carry a property_public_id — each
  // item then navigates into that item's own property's Recommendations tab
  // instead of one generic "view all" target (there's no cross-property list).
  onSelectPreview?: (item: AttentionPreview) => void;
}

export function NeedsAttentionList({ buckets, onViewRecommendations, onSelectPreview }: Props) {
  const total = PRIORITIES.reduce((sum, p) => sum + (buckets[p.key]?.count ?? 0), 0);

  return (
    <div className="attention-list">
      <div className="attention-list-header">
        <h3>Needs attention</h3>
        {total > 0 && onViewRecommendations && (
          <button className="link" onClick={onViewRecommendations}>
            View all →
          </button>
        )}
      </div>
      {PRIORITIES.map(({ key, label, verdictClass }) => {
        const bucket = buckets[key];
        const count = bucket?.count ?? 0;
        return (
          <div className={`attention-bucket ${verdictClass}`} key={key}>
            <div className="attention-bucket-header">
              <span className="attention-bucket-label">{label}</span>
              <span className="attention-bucket-count">{count}</span>
            </div>
            {count === 0 ? (
              <span className="attention-bucket-empty">None pending</span>
            ) : (
              <ul className="attention-bucket-preview">
                {bucket.preview.map((item) => {
                  const body = (
                    <>
                      {item.company_domain && <span className="attention-bucket-domain">{item.company_domain}</span>}
                      {item.title}
                    </>
                  );
                  return (
                    <li key={item.id}>
                      {onSelectPreview && item.property_public_id ? (
                        <button className="link attention-bucket-link" onClick={() => onSelectPreview(item)}>
                          {body}
                        </button>
                      ) : (
                        body
                      )}
                    </li>
                  );
                })}
              </ul>
            )}
          </div>
        );
      })}
    </div>
  );
}
