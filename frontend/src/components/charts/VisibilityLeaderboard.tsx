import "./charts.css";

import type { VisibilityLeaderboardEntry } from "../../types";

interface VisibilityLeaderboardProps {
  entries: VisibilityLeaderboardEntry[];
}

// Ranked "1. YourBrand — 7.2%" list, the same shape Profound's AEO snapshot leads
// with. entries already includes every tracked competitor (see
// audit_scoring._visibility_leaderboard) — a competitor with 0% still shows up
// ranked last rather than disappearing, so "no competitors mentioned" reads
// clearly instead of looking like missing data.
export function VisibilityLeaderboard({ entries }: VisibilityLeaderboardProps) {
  if (entries.length === 0) return null;

  return (
    <div className="leaderboard">
      {entries.map((entry, i) => (
        <div key={entry.name} className={`leaderboard-row${entry.is_brand ? " leaderboard-row-brand" : ""}`}>
          <span className="leaderboard-rank">{i + 1}</span>
          <span className="leaderboard-name">
            {entry.name}
            {entry.is_brand && <span className="leaderboard-you">Your brand</span>}
          </span>
          <span className="leaderboard-pct">{Math.round(entry.visibility_pct * 1000) / 10}%</span>
        </div>
      ))}
    </div>
  );
}
