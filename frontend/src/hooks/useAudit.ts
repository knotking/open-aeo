import { useQuery } from "@tanstack/react-query";
import { fetchAuditCategories, fetchAuditModes } from "../api/client";

// useRunAudit (and its standalone Audit Framework trigger UI) was removed when the
// Audit Framework was folded into the AEO Agent page as its synthetic final stage —
// POST /api/audits is still a real, working, low-level endpoint (scripting/CI), just
// no longer driven from a frontend hook.

export function useAuditModes() {
  return useQuery({
    queryKey: ["audit-modes"],
    queryFn: fetchAuditModes,
    staleTime: Infinity, // static per backend deploy
  });
}

// The default per-category weights, used by a property workspace's Scan & Settings
// tab to prefill/reset its weight-override editor.
export function useAuditCategories() {
  return useQuery({
    queryKey: ["audit-categories"],
    queryFn: fetchAuditCategories,
    staleTime: Infinity, // static per backend deploy
  });
}
