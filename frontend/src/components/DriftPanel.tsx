import type { CitationChangeKind, PropertyDrift } from "../types";

const KIND_LABEL: Record<CitationChangeKind, string> = {
  citation_gained: "Gained citation",
  citation_lost: "Lost citation",
  mention_gained: "Newly mentioned",
  mention_lost: "No longer mentioned",
};

const KIND_IS_GOOD: Record<CitationChangeKind, boolean> = {
  citation_gained: true,
  citation_lost: false,
  mention_gained: true,
  mention_lost: false,
};

export function DriftPanel({ drift }: { drift: PropertyDrift }) {
  const { category_deltas, citation_changes } = drift;
  if (category_deltas.length === 0 && citation_changes.length === 0) {
    return null;
  }

  return (
    <div className="drift-panel">
      <h3>Since last scan</h3>
      {category_deltas.length > 0 && (
        <ul className="drift-list">
          {category_deltas.map((d) => (
            <li key={d.category_id} className={`drift-item ${d.delta >= 0 ? "drift-good" : "drift-bad"}`}>
              <span className="drift-label">{d.name}</span>
              <span className="drift-detail">
                {d.previous_score.toFixed(0)} → {d.current_score.toFixed(0)} ({d.delta >= 0 ? "+" : ""}
                {d.delta.toFixed(1)})
              </span>
            </li>
          ))}
        </ul>
      )}
      {citation_changes.length > 0 && (
        <ul className="drift-list">
          {citation_changes.map((c, i) => (
            <li key={`${c.question}-${c.engine}-${i}`} className={`drift-item ${KIND_IS_GOOD[c.kind] ? "drift-good" : "drift-bad"}`}>
              <span className="drift-label">
                {KIND_LABEL[c.kind]} — {c.engine}
              </span>
              <span className="drift-detail">&ldquo;{c.question}&rdquo;</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
