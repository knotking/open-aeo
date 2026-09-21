import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { useAudience } from "../../hooks/useResearch";
import {
  useCurrentPositioning,
  usePositioningHistory,
  usePositioningRuns,
  useTriggerPositioningRun,
} from "../../hooks/usePositioning";
import type { PropertyDetail } from "../../types";

export function PositioningTab({ property }: { property: PropertyDetail }) {
  const publicId = property.public_id;
  const queryClient = useQueryClient();
  const { data: icps } = useAudience(publicId);
  const { data: runs } = usePositioningRuns(publicId);
  const { data: positioning } = useCurrentPositioning(publicId);
  const { data: history } = usePositioningHistory(publicId);
  const triggerRun = useTriggerPositioningRun(publicId);

  const [showHistory, setShowHistory] = useState(false);

  const hasGroundingData = (icps?.length ?? 0) > 0;
  const latestRun = runs?.[0] ?? null;
  const isRunning = latestRun?.status === "running";

  // Same fix AudienceTab.tsx needed after shipping without it: usePositioningRuns
  // polls the run itself to completion, but nothing else refetches on its own —
  // the new Positioning row only exists once the run is done, so once it leaves
  // "running" here, pull the current/history queries fresh.
  const previousStatus = useRef<string | null>(null);
  useEffect(() => {
    if (previousStatus.current === "running" && latestRun && latestRun.status !== "running") {
      queryClient.invalidateQueries({ queryKey: ["positioning", publicId] });
      queryClient.invalidateQueries({ queryKey: ["positioning-history", publicId] });
    }
    previousStatus.current = latestRun?.status ?? null;
  }, [latestRun, queryClient, publicId]);

  const pastHistory = (history ?? []).filter((p) => p.id !== positioning?.id);

  return (
    <div>
      <h3>Run positioning</h3>
      <p className="muted">
        Synthesizes this property's Grounding Loop data (ICPs, personas, competitive signals, Voice of
        Customer — see Audience tab) into a value proposition and evidence-grounded differentiation
        messaging. Flags itself as possibly stale if that data changes after generation.
      </p>

      {!hasGroundingData ? (
        <p className="muted">
          No Grounding Loop data yet for this property — run research from the Audience tab first.
        </p>
      ) : (
        <form
          className="run-form"
          onSubmit={(e) => {
            e.preventDefault();
            triggerRun.mutate();
          }}
        >
          <button type="submit" disabled={triggerRun.isPending || isRunning}>
            {isRunning ? "Positioning running…" : triggerRun.isPending ? "Starting…" : "Run positioning"}
          </button>
        </form>
      )}
      {triggerRun.error && <p className="error">{(triggerRun.error as Error).message}</p>}
      {latestRun && (latestRun.status === "running" || latestRun.status === "failed") && (
        <p className="muted">
          {latestRun.status === "failed"
            ? `Failed: ${latestRun.error}`
            : `Running — ${latestRun.current_stage ?? "starting…"}`}
        </p>
      )}

      {!positioning && !isRunning && (
        <p className="muted">No positioning has been generated for this property yet.</p>
      )}

      {positioning && (
        <>
          {positioning.is_stale && (
            <div className="stale-banner">
              Grounding Loop data has changed since this was generated — consider running positioning
              again.
            </div>
          )}

          <h3>Value proposition</h3>
          <p>{positioning.value_proposition}</p>

          {positioning.differentiation_points.length > 0 && (
            <>
              <h3>Differentiation</h3>
              <ul className="evidence-list">
                {positioning.differentiation_points.map((d, i) => (
                  <li key={i} className="evidence-item">
                    <p>{d.point}</p>
                    <p className="muted">Evidence: {d.evidence}</p>
                  </li>
                ))}
              </ul>
            </>
          )}

          {positioning.messaging_pillars.length > 0 && (
            <>
              <h3>Messaging pillars</h3>
              <ul className="evidence-list">
                {positioning.messaging_pillars.map((p, i) => (
                  <li key={i} className="evidence-item">
                    <strong>{p.pillar}</strong>
                    <p>{p.description}</p>
                    <p className="muted">Evidence: {p.evidence}</p>
                  </li>
                ))}
              </ul>
            </>
          )}

          {pastHistory.length > 0 && (
            <>
              <button type="button" className="link" onClick={() => setShowHistory((v) => !v)}>
                {showHistory ? "Hide" : "Show"} previous versions ({pastHistory.length})
              </button>
              {showHistory && (
                <ul className="positioning-history-list">
                  {pastHistory.map((p) => (
                    <li key={p.id} className="card positioning-history-item">
                      <p className="muted">{new Date(p.created_at).toLocaleString()}</p>
                      <p>{p.value_proposition}</p>
                    </li>
                  ))}
                </ul>
              )}
            </>
          )}
        </>
      )}
    </div>
  );
}
