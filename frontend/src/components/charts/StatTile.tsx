import "./chartTokens.css";
import "./charts.css";

export interface StatTileDelta {
  value: number;
  label: string; // e.g. "vs previous 5 runs"
  isGood: boolean; // caller decides whether this delta reads as good or bad
}

interface StatTileProps {
  label: string;
  value: number | string;
  suffix?: string; // e.g. "%" or "/100"
  delta?: StatTileDelta | null;
  sparkline?: number[] | null; // chronological, last = current period
}

function formatCompact(n: number): string {
  if (!Number.isFinite(n)) return "—";
  if (Math.abs(n) >= 1_000_000) return (n / 1_000_000).toFixed(1) + "M";
  if (Math.abs(n) >= 1_000) return (n / 1_000).toFixed(1) + "K";
  return Number.isInteger(n) ? String(n) : n.toFixed(1);
}

export function Sparkline({ points }: { points: number[] }) {
  const width = 64;
  const height = 20;
  const min = Math.min(...points);
  const max = Math.max(...points);
  const range = max - min || 1;
  const step = width / (points.length - 1);
  const coords = points.map((p, i) => [i * step, height - ((p - min) / range) * height]);
  const path = coords.map(([x, y], i) => `${i === 0 ? "M" : "L"}${x.toFixed(1)},${y.toFixed(1)}`).join(" ");
  const [lastX, lastY] = coords[coords.length - 1];

  return (
    <svg width={width} height={height} className="stat-sparkline" aria-hidden="true">
      <path d={path} fill="none" stroke="var(--muted)" strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />
      <circle cx={lastX} cy={lastY} r={3} fill="var(--series-1)" />
    </svg>
  );
}

export function StatTile({ label, value, suffix, delta, sparkline }: StatTileProps) {
  const displayValue = typeof value === "number" ? formatCompact(value) : value;
  const hasSparkline = sparkline && sparkline.length >= 2;

  return (
    <div className="stat-tile">
      <span className="stat-label">{label}</span>
      <div className="stat-value-row">
        <span className="stat-value">
          {displayValue}
          {suffix && <span className="stat-suffix">{suffix}</span>}
        </span>
        {hasSparkline && <Sparkline points={sparkline!} />}
      </div>
      {delta && (
        <span className={`stat-delta ${delta.isGood ? "delta-good" : "delta-bad"}`}>
          {delta.value > 0 ? "+" : ""}
          {delta.value} {delta.label}
        </span>
      )}
    </div>
  );
}
