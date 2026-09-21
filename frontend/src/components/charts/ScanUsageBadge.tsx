import "./charts.css";

import { useScanUsage } from "../../hooks/useLlmUsage";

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

// Shown next to a scan's snapshot — same "don't fabricate, degrade gracefully"
// pattern as the rest of the report: no bar/number renders until real usage
// rows exist for this run (older runs predate LlmUsage entirely, see
// core/models.py's docstring on why it's nullable).
export function ScanUsageBadge({ runId }: { runId: number | null }) {
  const { data } = useScanUsage(runId);

  if (!data || data.usage.length === 0) return null;

  const byProvider = new Map<string, { calls: number; input: number; output: number; cost: number }>();
  for (const row of data.usage) {
    const bucket = byProvider.get(row.provider) ?? { calls: 0, input: 0, output: 0, cost: 0 };
    bucket.calls += 1;
    bucket.input += row.input_tokens;
    bucket.output += row.output_tokens;
    bucket.cost += row.estimated_cost_usd;
    byProvider.set(row.provider, bucket);
  }
  const rows = [...byProvider.entries()].sort(([, a], [, b]) => b.cost - a.cost);

  return (
    <details className="usage-badge">
      <summary>
        Scan cost: {formatTokens(data.total_input_tokens + data.total_output_tokens)} tokens ·{" "}
        {formatCost(data.total_estimated_cost_usd)} estimated
      </summary>
      <table className="usage-badge-table">
        <thead>
          <tr>
            <th>LLM</th>
            <th>Calls</th>
            <th>Tokens (in / out)</th>
            <th>Est. cost</th>
          </tr>
        </thead>
        <tbody>
          {rows.map(([provider, b]) => (
            <tr key={provider}>
              <td>{PROVIDER_LABELS[provider] ?? provider}</td>
              <td>{b.calls}</td>
              <td>
                {formatTokens(b.input)} / {formatTokens(b.output)}
              </td>
              <td>{formatCost(b.cost)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </details>
  );
}
