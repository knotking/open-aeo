import { DriftPanel } from "../../components/DriftPanel";
import { OverviewInsight } from "../../components/OverviewInsight";
import { RunProgress } from "../../components/RunProgress";
import { LineChart } from "../../components/charts/LineChart";
import { ScanUsageBadge } from "../../components/charts/ScanUsageBadge";
import { ScoreGauge } from "../../components/charts/ScoreGauge";
import { SnapshotCard } from "../../components/charts/SnapshotCard";
import type { StatTileDelta } from "../../components/charts/StatTile";
import { VisibilityLeaderboard } from "../../components/charts/VisibilityLeaderboard";
import {
  authorityVerdict,
  citationRateVerdict,
  discoverabilityVerdict,
  sentimentVerdict,
} from "../../components/charts/snapshotThresholds";
import { usePropertyOverview, usePropertyTimeline } from "../../hooks/useProperties";
import type { AgentRun, PropertyDetail } from "../../types";

interface Props {
  property: PropertyDetail;
  latestRun: AgentRun | null;
  runs: AgentRun[];
  onNavigateToRecommendations?: () => void;
}

function deltaFrom(values: number[]): StatTileDelta | null {
  if (values.length < 2) return null;
  const diff = Math.round((values[values.length - 1] - values[values.length - 2]) * 10) / 10;
  return { value: diff, label: "vs previous run", isGood: diff >= 0 };
}

function pct1(fraction: number): number {
  return Math.round(fraction * 1000) / 10;
}

export function AnalysisTab({ property, latestRun, runs, onNavigateToRecommendations }: Props) {
  const { data: overview } = usePropertyOverview(property.public_id);
  const { data: timeline } = usePropertyTimeline(property.public_id);

  // Oldest -> newest, only runs with a real measured summary — feeds both the
  // "latest value" shown on each stat tile and its sparkline/delta.
  const measuredRuns = [...runs].filter((r) => r.status === "completed" && r.summary).reverse();
  const seriesFor = (key: "discoverability" | "citation_rate" | "authority") =>
    measuredRuns.map((r) => Math.round(r.summary![key] * 1000) / 10);
  const discoverabilitySeries = seriesFor("discoverability");
  const citationRateSeries = seriesFor("citation_rate");
  const authoritySeries = seriesFor("authority");
  const latestCompletedRun = measuredRuns[measuredRuns.length - 1];

  // brand_sentiment/visibility_leaderboard are nested (unlike the flat 0-1 fields
  // seriesFor reads), and sentiment is only meaningful on runs where the brand
  // was actually mentioned at least once — skip the rest rather than plotting a
  // false 0%.
  const sentimentSeries = measuredRuns
    .map((r) => r.summary?.brand_sentiment)
    .filter((s): s is NonNullable<typeof s> => !!s && s.classified_count > 0)
    .map((s) => Math.round(s.positive_pct * 1000) / 10);
  const latestSentiment = latestCompletedRun?.summary?.brand_sentiment ?? null;
  const hasSentiment = !!latestSentiment && latestSentiment.classified_count > 0;
  const leaderboard = latestCompletedRun?.summary?.visibility_leaderboard ?? [];

  const categoryEntries = overview ? Object.values(overview.category_trend).sort((a, b) => b.weight - a.weight) : [];

  // Real timestamps (unlike category_trend's oldest->newest score arrays, which
  // carry no per-point date) — derived from the property's own timeline, which
  // already has one for every run.
  const overallScoreSeries = (timeline ?? [])
    .map((entry) => {
      const score = entry.kind === "audit_run" ? entry.overall_score : entry.audit_overall_score;
      return score == null ? null : { x: new Date(entry.timestamp).getTime(), y: score };
    })
    .filter((p): p is { x: number; y: number } => p !== null)
    .sort((a, b) => a.x - b.x);

  return (
    <div>
      {latestRun && (latestRun.status === "running" || latestRun.status === "failed") && (
        <RunProgress run={latestRun} />
      )}

      {!overview && <p className="muted">Loading analysis…</p>}

      {overview && (
        <>
          {latestCompletedRun?.summary && (
            <div className="snapshot-section">
              <h3>{property.company_name}'s AEO snapshot</h3>
              <p className="snapshot-intro">
                Open AEO monitors {property.company_name}'s AI visibility by sending buyer questions to Answer Engines
                and analyzing the responses.
              </p>
              <ScanUsageBadge runId={latestCompletedRun?.id ?? null} />

              <VisibilityLeaderboard entries={leaderboard} />

              <div className="snapshot-grid">
                <SnapshotCard
                  label="Visibility score"
                  description={`${property.company_name} is mentioned in ${pct1(latestCompletedRun.summary.discoverability)}% of AI-generated answers to the buyer questions we tested.`}
                  valuePct={latestCompletedRun.summary.discoverability}
                  verdict={discoverabilityVerdict(latestCompletedRun.summary.discoverability)}
                  sparkline={discoverabilitySeries}
                  delta={deltaFrom(discoverabilitySeries)}
                />
                <SnapshotCard
                  label="Positive sentiment"
                  description={
                    hasSentiment
                      ? `When ${property.company_name} is mentioned, sentiment reads positive ${pct1(latestSentiment!.positive_pct)}% of the time.`
                      : `Not enough brand mentions yet to score sentiment.`
                  }
                  valuePct={hasSentiment ? latestSentiment!.positive_pct : null}
                  verdict={hasSentiment ? sentimentVerdict(latestSentiment!.positive_pct) : null}
                  sparkline={sentimentSeries}
                  delta={deltaFrom(sentimentSeries)}
                />
                <SnapshotCard
                  label="Citation share"
                  description={`${property.company_domain} is cited as a source in ${pct1(latestCompletedRun.summary.citation_rate)}% of grounded engine responses.`}
                  valuePct={latestCompletedRun.summary.citation_rate}
                  verdict={citationRateVerdict(latestCompletedRun.summary.citation_rate)}
                  sparkline={citationRateSeries}
                  delta={deltaFrom(citationRateSeries)}
                />
                <SnapshotCard
                  label="Authority"
                  description={`Of all brand mentions across tested engines, ${pct1(latestCompletedRun.summary.authority)}% went to ${property.company_name} rather than a competitor.`}
                  valuePct={latestCompletedRun.summary.authority}
                  verdict={authorityVerdict(latestCompletedRun.summary.authority)}
                  sparkline={authoritySeries}
                  delta={deltaFrom(authoritySeries)}
                />
              </div>
            </div>
          )}

          <div className="overview-summary">
            {overview.latest_audit ? (
              <ScoreGauge score={overview.latest_audit.overall_score} verdict={overview.latest_audit.overall_verdict} />
            ) : (
              <ScoreGauge score={0} verdict="not_assessed" label="No scan yet" />
            )}
          </div>

          <OverviewInsight insight={overview.insight} onViewRecommendations={onNavigateToRecommendations} />

          {overview.drift && <DriftPanel drift={overview.drift} />}

          <LineChart
            title="Overall score trend"
            series={[{ key: "overall", label: "Overall score", color: "var(--series-1)", points: overallScoreSeries }]}
          />

          {categoryEntries.length > 0 && (
            <>
              <h3>Trending by dimension</h3>
              <div className="charts-row">
                {categoryEntries.map((entry) => (
                  <LineChart
                    key={entry.name}
                    title={`${entry.name} (${entry.weight}%)`}
                    height={140}
                    xFormat={(v) => `Run ${v + 1}`}
                    series={[
                      {
                        key: entry.name,
                        label: entry.name,
                        color: "var(--series-1)",
                        points: entry.scores.map((score, i) => ({ x: i, y: score })),
                      },
                    ]}
                  />
                ))}
              </div>
            </>
          )}
        </>
      )}
    </div>
  );
}
