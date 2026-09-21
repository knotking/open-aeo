import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import {
  useAudience,
  useCompetitiveSignals,
  useResearchRuns,
  useTriggerResearchRun,
  useVoiceOfCustomer,
} from "../../hooks/useResearch";
import type { CompetitiveSignal, CompetitiveSignalType, PropertyDetail } from "../../types";

const SIGNAL_TYPE_LABEL: Record<CompetitiveSignalType, string> = {
  self_positioning: "Self-positioning",
  comparison_presence: "Comparison content",
  citation_share: "Citation share",
};

function groupByCompetitor(signals: CompetitiveSignal[]): Map<string, CompetitiveSignal[]> {
  const grouped = new Map<string, CompetitiveSignal[]>();
  for (const signal of signals) {
    const existing = grouped.get(signal.competitor_name) ?? [];
    existing.push(signal);
    grouped.set(signal.competitor_name, existing);
  }
  return grouped;
}

export function AudienceTab({ property }: { property: PropertyDetail }) {
  const publicId = property.public_id;
  const queryClient = useQueryClient();
  const { data: runs } = useResearchRuns(publicId);
  const { data: icps } = useAudience(publicId);
  const { data: signals } = useCompetitiveSignals(publicId);
  const { data: voc } = useVoiceOfCustomer(publicId);
  const triggerRun = useTriggerResearchRun(publicId);

  const [competitorsInput, setCompetitorsInput] = useState("");

  const latestRun = runs?.[0] ?? null;
  const isRunning = latestRun?.status === "running";
  const hasAnyData = (icps && icps.length > 0) || (signals && signals.length > 0) || voc;

  // useResearchRuns polls the run itself to completion, but nothing else refetches
  // on its own — ICP/persona/competitive-signal/VoC writes only exist once the run
  // is done, so once it leaves "running" here, pull those queries fresh. Same
  // pattern PropertyWorkspacePage.tsx already uses for the Scan/Analysis tabs.
  const previousStatus = useRef<string | null>(null);
  useEffect(() => {
    if (previousStatus.current === "running" && latestRun && latestRun.status !== "running") {
      queryClient.invalidateQueries({ queryKey: ["audience", publicId] });
      queryClient.invalidateQueries({ queryKey: ["competitive-signals", publicId] });
      queryClient.invalidateQueries({ queryKey: ["voice-of-customer", publicId] });
    }
    previousStatus.current = latestRun?.status ?? null;
  }, [latestRun, queryClient, publicId]);

  function handleRunResearch(e: React.FormEvent) {
    e.preventDefault();
    const competitors = competitorsInput
      .split(",")
      .map((c) => c.trim())
      .filter(Boolean);
    triggerRun.mutate({ competitors });
  }

  const signalsByCompetitor = groupByCompetitor(signals ?? []);

  return (
    <div>
      <h3>Run research</h3>
      <p className="muted">
        Gathers real, evidence-backed competitive signals and infers ICP segments/personas from this
        property's crawled content and recommendation history — a separate, less-frequent pass from an AEO
        scan (see Scan tab). Voice-of-Customer is synthesized from Reddit mentions already collected by past
        AEO runs, not a new data source.
      </p>
      <form className="run-form" onSubmit={handleRunResearch}>
        <input
          placeholder="Competitors (comma separated)"
          value={competitorsInput}
          onChange={(e) => setCompetitorsInput(e.target.value)}
        />
        <button type="submit" disabled={triggerRun.isPending || isRunning}>
          {isRunning ? "Research running…" : triggerRun.isPending ? "Starting…" : "Run research"}
        </button>
      </form>
      {triggerRun.error && <p className="error">{(triggerRun.error as Error).message}</p>}
      {latestRun && (latestRun.status === "running" || latestRun.status === "failed") && (
        <p className="muted">
          {latestRun.status === "failed"
            ? `Failed: ${latestRun.error}`
            : `Running — ${latestRun.current_stage ?? "starting…"}`}
        </p>
      )}

      {!hasAnyData && !isRunning && (
        <p className="muted">No research run has completed for this property yet.</p>
      )}

      {icps && icps.length > 0 && (
        <>
          <h3>Ideal customer profiles</h3>
          <div className="icp-list">
            {icps.map((icp) => (
              <div key={icp.id} className="card icp-card">
                <h4>{icp.segment_name}</h4>
                <p>{icp.description}</p>
                {icp.pain_points.length > 0 && (
                  <p className="muted">Pain points: {icp.pain_points.join("; ")}</p>
                )}
                {icp.personas.length > 0 && (
                  <ul className="persona-list">
                    {icp.personas.map((persona) => (
                      <li key={persona.id} className="persona-item">
                        <strong>{persona.name}</strong> — {persona.role_title}
                        {persona.goals.length > 0 && <p className="muted">Goals: {persona.goals.join("; ")}</p>}
                        {persona.pain_points.length > 0 && (
                          <p className="muted">Pain points: {persona.pain_points.join("; ")}</p>
                        )}
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            ))}
          </div>
        </>
      )}

      {signalsByCompetitor.size > 0 && (
        <>
          <h3>Competitive signals</h3>
          <div className="competitor-list">
            {Array.from(signalsByCompetitor.entries()).map(([competitorName, competitorSignals]) => (
              <div key={competitorName} className="card competitor-card">
                <h4>{competitorName}</h4>
                <ul className="signal-list">
                  {competitorSignals.map((signal) => (
                    <li key={signal.id} className="signal-item">
                      <span className="signal-type-badge">{SIGNAL_TYPE_LABEL[signal.signal_type]}</span>
                      <p>{signal.summary}</p>
                      {signal.source_url && (
                        <a href={signal.source_url} target="_blank" rel="noreferrer" className="muted">
                          source
                        </a>
                      )}
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        </>
      )}

      {voc && (
        <>
          <h3>Voice of customer</h3>
          <div className="card voc-card">
            <p className="muted">
              From {voc.mention_count} Reddit mention{voc.mention_count === 1 ? "" : "s"} collected across past
              AEO scans.
            </p>
            <p>
              Sentiment: {voc.sentiment_breakdown.positive} positive · {voc.sentiment_breakdown.neutral} neutral ·{" "}
              {voc.sentiment_breakdown.negative} negative
            </p>
            {voc.top_alternatives.length > 0 && (
              <p>
                Top alternatives mentioned:{" "}
                {voc.top_alternatives.map((alt) => `${alt.name} (${alt.count})`).join(", ")}
              </p>
            )}
            {voc.recurring_themes.length > 0 && (
              <ul>
                {voc.recurring_themes.map((theme, i) => (
                  <li key={i}>{theme}</li>
                ))}
              </ul>
            )}
          </div>
        </>
      )}
    </div>
  );
}
