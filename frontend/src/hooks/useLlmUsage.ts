import { useQuery } from "@tanstack/react-query";
import { fetchLlmUsageSummary, fetchScanUsage } from "../api/client";

export function useScanUsage(runId: number | null) {
  return useQuery({
    queryKey: ["scan-usage", runId],
    queryFn: () => fetchScanUsage(runId as number),
    enabled: runId !== null,
  });
}

export function useLlmUsageSummary(userId?: number) {
  return useQuery({
    queryKey: ["llm-usage-summary", userId ?? "all"],
    queryFn: () => fetchLlmUsageSummary(userId),
  });
}
