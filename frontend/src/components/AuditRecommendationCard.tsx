import type { AuditRecommendation } from "../types";

export function AuditRecommendationCard({ rec }: { rec: AuditRecommendation }) {
  return (
    <div className={`card audit-rec-card severity-${rec.severity}`}>
      <div className="audit-rec-header">
        <span className={`audit-rec-severity severity-badge-${rec.severity}`}>{rec.severity}</span>
        <span className="audit-rec-category">{rec.category_id.replace(/_/g, " ")}</span>
        <span className="audit-rec-effort">effort: {rec.estimated_effort}</span>
        <span className="audit-rec-gain">+{rec.expected_category_score_gain} pts</span>
      </div>
      <h4>{rec.title}</h4>
      <p className="audit-rec-cause">
        <strong>Why:</strong> {rec.root_cause}
      </p>
      <p className="audit-rec-impact">
        <strong>Impact:</strong> {rec.business_impact}
      </p>
      <p className="audit-rec-fix">
        <strong>Fix:</strong> {rec.how_to_fix}
      </p>
    </div>
  );
}
