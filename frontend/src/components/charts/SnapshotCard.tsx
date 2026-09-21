import "./chartTokens.css";
import "./charts.css";

import { Sparkline } from "./StatTile";
import type { StatTileDelta } from "./StatTile";
import type { SnapshotVerdict } from "./snapshotThresholds";

interface SnapshotCardProps {
  label: string;
  // Plain-English restatement of what the number means, filled in with the real
  // value/company name by the caller — the thing that makes this read as a
  // snapshot card rather than a bare stat tile.
  description: string;
  valuePct: number | null; // fraction 0-1; null when there isn't enough data to score
  verdict: SnapshotVerdict | null;
  sparkline?: number[] | null;
  delta?: StatTileDelta | null;
}

export function SnapshotCard({ label, description, valuePct, verdict, sparkline, delta }: SnapshotCardProps) {
  const hasSparkline = sparkline && sparkline.length >= 2;
  const displayValue = valuePct == null ? "—" : `${Math.round(valuePct * 1000) / 10}`;

  return (
    <div className="snapshot-card">
      <div className="snapshot-card-head">
        <span className="snapshot-label">{label}</span>
        {verdict && <span className={`snapshot-chip snapshot-chip-${verdict.tone}`}>{verdict.label}</span>}
      </div>
      <p className="snapshot-description">{description}</p>
      <div className="snapshot-value-row">
        <span className="snapshot-value">
          {displayValue}
          {valuePct != null && <span className="stat-suffix">%</span>}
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
