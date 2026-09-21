import { useState } from "react";
import type { AuditCategoryScore } from "../types";

export function AuditCategoryCard({ category }: { category: AuditCategoryScore }) {
  const [expanded, setExpanded] = useState(false);

  return (
    <div className={`audit-cat-card verdict-${category.not_assessed ? "not_assessed" : category.verdict}`}>
      <div className="audit-cat-header" onClick={() => setExpanded((v) => !v)}>
        <span className="audit-cat-name">{category.category_name}</span>
        <span className="audit-cat-weight">{category.weight}%</span>
        {category.not_assessed ? (
          <span className="audit-cat-score not-assessed">not assessed</span>
        ) : (
          <span className="audit-cat-score">{category.score.toFixed(0)}</span>
        )}
      </div>
      {expanded && (
        <ul className="audit-check-list">
          {category.check_results.map((check) => (
            <li key={check.check_id} className={check.skipped ? "skipped" : ""}>
              <span className="check-id">{check.check_id.replace(/_/g, " ")}</span>
              {check.skipped ? (
                <span className="check-skip-reason">{check.skip_reason}</span>
              ) : (
                <span className="check-score">{check.score?.toFixed(0)}</span>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
