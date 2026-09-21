import type { PropertyTimelineEntry } from "./types";

export function timelineSummary(entry: PropertyTimelineEntry): string {
  if (entry.kind === "audit_run") {
    return `Audit Framework (standalone) — ${entry.mode} — score ${entry.overall_score?.toFixed(0)} (${entry.overall_verdict})`;
  }
  const disc = entry.summary?.discoverability;
  const aeoPart = `AEO Agent run — ${entry.status}${disc !== undefined ? ` — discoverability ${(disc * 100).toFixed(0)}%` : ""}`;
  if (entry.audit_run_id && entry.audit_overall_score !== null && entry.audit_overall_score !== undefined) {
    return `${aeoPart} · Audit score ${entry.audit_overall_score.toFixed(0)} (${entry.audit_overall_verdict})`;
  }
  return aeoPart;
}
