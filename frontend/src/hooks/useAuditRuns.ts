import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { createRun, fetchPipelineStages, fetchRuns } from "../api/client";
import type { AgentRunCreate } from "../types";

export function useAuditRuns() {
  return useQuery({
    queryKey: ["runs"],
    queryFn: fetchRuns,
    // Poll while any run is still in flight, so the "Run Audit" trigger's status
    // flips from running -> completed/failed without a manual refresh.
    refetchInterval: (query) => {
      const runs = query.state.data;
      const hasActiveRun = runs?.some((run) => run.status === "running");
      return hasActiveRun ? 2000 : false;
    },
  });
}

export function usePipelineStages() {
  return useQuery({
    queryKey: ["pipeline-stages"],
    queryFn: fetchPipelineStages,
    staleTime: Infinity, // static per backend deploy, no need to refetch
  });
}

export function useCreateRun() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: AgentRunCreate) => createRun(payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["runs"] });
    },
  });
}
