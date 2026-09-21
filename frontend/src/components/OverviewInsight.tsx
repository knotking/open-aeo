// Accepts either the property-level OverviewInsight or the Home dashboard's
// HomeInsight — both are "one templated sentence", this component only ever
// renders .message, so it's shared structurally rather than by a named union.
interface Props {
  insight: { message: string } | null;
  onViewRecommendations?: () => void;
}

export function OverviewInsight({ insight, onViewRecommendations }: Props) {
  if (!insight) {
    return (
      <div className="overview-insight overview-insight-empty">
        No audit runs yet — trigger the AEO Agent to get a category breakdown and a first insight.
      </div>
    );
  }

  return (
    <div className="overview-insight">
      <span>{insight.message}</span>
      {onViewRecommendations && (
        <button className="link" onClick={onViewRecommendations}>
          View recommendations →
        </button>
      )}
    </div>
  );
}
