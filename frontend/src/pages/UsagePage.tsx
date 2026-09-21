import { useState } from "react";
import { useIdentity } from "../hooks/useIdentity";
import { useLlmUsageSummary } from "../hooks/useLlmUsage";
import type { LlmUsageBucket } from "../types";
import "../components/charts/charts.css";

const PURPOSE_LABELS: Record<string, string> = {
  citation_check: "Citation checking",
  sentiment_scoring: "Sentiment scoring",
  aeo_analyst: "Executive report",
};

const PROVIDER_LABELS: Record<string, string> = {
  gemini: "Gemini",
  anthropic: "Anthropic",
  perplexity: "Perplexity",
  openrouter: "Hermes (OpenRouter)",
};

function formatTokens(n: number): string {
  return n.toLocaleString();
}

function formatCost(usd: number): string {
  if (usd === 0) return "$0.00";
  return usd < 0.01 ? `$${usd.toFixed(4)}` : `$${usd.toFixed(2)}`;
}

function UsageBreakdownTable({
  title,
  rowLabel,
  labels,
  buckets,
}: {
  title: string;
  rowLabel: string;
  labels: Record<string, string>;
  buckets: Partial<Record<string, LlmUsageBucket>>;
}) {
  const entries = Object.entries(buckets) as [string, LlmUsageBucket][];
  if (entries.length === 0) return null;

  return (
    <div className="usage-breakdown">
      <h3>{title}</h3>
      <table className="usage-badge-table">
        <thead>
          <tr>
            <th>{rowLabel}</th>
            <th>Calls</th>
            <th>Input tokens</th>
            <th>Output tokens</th>
            <th>Estimated cost</th>
          </tr>
        </thead>
        <tbody>
          {entries
            .sort(([, a], [, b]) => b.estimated_cost_usd - a.estimated_cost_usd)
            .map(([key, totals]) => (
              <tr key={key}>
                <td>{labels[key] ?? key}</td>
                <td>{totals.calls}</td>
                <td>{formatTokens(totals.input_tokens)}</td>
                <td>{formatTokens(totals.output_tokens)}</td>
                <td>{formatCost(totals.estimated_cost_usd)}</td>
              </tr>
            ))}
        </tbody>
      </table>
    </div>
  );
}

export function UsagePage() {
  const { userId } = useIdentity();
  const [mineOnly, setMineOnly] = useState(false);
  // "Everyone" is the default (no filter) — maps to /api/admin/llm-usage's own
  // default (see api/domains.py's get_llm_usage), team-wide unless ?user_id=
  // narrows it.
  const { data, isLoading, error } = useLlmUsageSummary(mineOnly && userId !== null ? userId : undefined);

  return (
    <section>
      <h2>LLM Usage</h2>
      <p className="muted">
        Token counts and estimated cost for every LLM call the AEO pipeline has made — citation checking, sentiment
        scoring, and executive report generation. Costs are estimates against list pricing, not a verified invoice
        figure (see backend/open_aeo/llm_pricing.py).
      </p>

      <label className="usage-mine-toggle">
        <input
          type="checkbox"
          checked={mineOnly}
          onChange={(e) => setMineOnly(e.target.checked)}
          disabled={userId === null}
        />
        My usage only
      </label>

      {isLoading && <p className="muted">Loading usage…</p>}
      {error && <p className="error">Failed to load usage: {(error as Error).message}</p>}

      {data && (
        <>
          <div className="kpi-row">
            <div className="stat-tile">
              <span className="stat-label">Total calls</span>
              <div className="stat-value-row">
                <span className="stat-value">{data.total_calls}</span>
              </div>
            </div>
            <div className="stat-tile">
              <span className="stat-label">Input tokens</span>
              <div className="stat-value-row">
                <span className="stat-value">{formatTokens(data.total_input_tokens)}</span>
              </div>
            </div>
            <div className="stat-tile">
              <span className="stat-label">Output tokens</span>
              <div className="stat-value-row">
                <span className="stat-value">{formatTokens(data.total_output_tokens)}</span>
              </div>
            </div>
            <div className="stat-tile">
              <span className="stat-label">Estimated cost</span>
              <div className="stat-value-row">
                <span className="stat-value">{formatCost(data.total_estimated_cost_usd)}</span>
              </div>
            </div>
          </div>

          {data.total_calls === 0 ? (
            <p className="skipped">No LLM usage recorded yet — run a scan to see costs here.</p>
          ) : (
            <>
              <UsageBreakdownTable title="By LLM" rowLabel="Provider" labels={PROVIDER_LABELS} buckets={data.by_provider} />
              <UsageBreakdownTable title="By pipeline stage" rowLabel="Stage" labels={PURPOSE_LABELS} buckets={data.by_purpose} />
            </>
          )}
        </>
      )}
    </section>
  );
}
