// Qualitative bands for the AEO snapshot cards (SnapshotCard.tsx) — modeled on
// Profound's own AEO report, which reads a 7.2% mention share as "Poor" and an
// 11.2% citation share / 90% positive-sentiment rate as "Good". Mention/citation
// rates run far lower than the 0-100 audit-checklist scores backend/open_aeo/
// audit/scoring/thresholds.py bands, so they need their own scale rather than
// reusing that one. These are a starting calibration, not a scientifically
// derived cutoff — adjust the floors below as real scan data accumulates.
export type SnapshotTone = "bad" | "good" | "great";

export interface SnapshotVerdict {
  label: "Poor" | "Good" | "Great";
  tone: SnapshotTone;
}

type Band = [floor: number, verdict: SnapshotVerdict];

const POOR: SnapshotVerdict = { label: "Poor", tone: "bad" };
const GOOD: SnapshotVerdict = { label: "Good", tone: "good" };
const GREAT: SnapshotVerdict = { label: "Great", tone: "great" };

function bandFor(bands: Band[], pct: number): SnapshotVerdict {
  for (const [floor, verdict] of bands) {
    if (pct >= floor) return verdict;
  }
  return bands[bands.length - 1][1];
}

// Discoverability and citation rate are both "share of tested responses" —
// same scale, same bands.
const MENTION_BANDS: Band[] = [
  [0.3, GREAT],
  [0.1, GOOD],
  [0, POOR],
];

// Authority is brand-vs-competitor share of mentions — 50% is rough parity with
// competitors, so the bands sit higher than the plain mention-rate ones above.
const AUTHORITY_BANDS: Band[] = [
  [0.6, GREAT],
  [0.3, GOOD],
  [0, POOR],
];

const SENTIMENT_BANDS: Band[] = [
  [0.8, GREAT],
  [0.5, GOOD],
  [0, POOR],
];

export function discoverabilityVerdict(pct: number): SnapshotVerdict {
  return bandFor(MENTION_BANDS, pct);
}

export function citationRateVerdict(pct: number): SnapshotVerdict {
  return bandFor(MENTION_BANDS, pct);
}

export function authorityVerdict(pct: number): SnapshotVerdict {
  return bandFor(AUTHORITY_BANDS, pct);
}

export function sentimentVerdict(pct: number): SnapshotVerdict {
  return bandFor(SENTIMENT_BANDS, pct);
}
