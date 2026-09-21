import { useRecommendationEvents } from "../hooks/useRecommendations";

function describeEvent(event: {
  event_type: string;
  actor: string;
  previous_value: Record<string, unknown> | null;
  new_value: Record<string, unknown> | null;
}) {
  if (event.event_type === "created") {
    return `Created by ${event.actor}`;
  }
  const field = event.event_type === "status_changed" ? "status" : "priority";
  const prev = event.previous_value?.[field];
  const next = event.new_value?.[field];
  return `${field} changed ${String(prev)} → ${String(next)} by ${event.actor}`;
}

export function RecommendationHistory({ recommendationId }: { recommendationId: number }) {
  const { data: events, isLoading } = useRecommendationEvents(recommendationId);

  if (isLoading) return <p className="muted">Loading history…</p>;
  if (!events || events.length === 0) return <p className="muted">No history.</p>;

  return (
    <ul className="event-history">
      {events.map((event) => (
        <li key={event.id}>
          <span className="event-desc">{describeEvent(event)}</span>
          <span className="event-time">{new Date(event.created_at).toLocaleString()}</span>
        </li>
      ))}
    </ul>
  );
}
