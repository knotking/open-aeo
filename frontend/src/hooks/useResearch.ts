import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  fetchAudience,
  fetchCompetitiveSignals,
  fetchResearchRuns,
  fetchVoiceOfCustomer,
  triggerResearchRun,
} from "../api/client";
import type { ResearchRunCreate } from "../types";

export function useResearchRuns(publicId: string | null) {
  return useQuery({
    queryKey: ["research-runs", publicId],
    queryFn: () => fetchResearchRuns(publicId as string),
    enabled: publicId !== null,
    // Poll while a research run is in flight, same reasoning as useAuditRuns.
    refetchInterval: (query) => {
      const runs = query.state.data;
      const hasActiveRun = runs?.some((run) => run.status === "running");
      return hasActiveRun ? 2000 : false;
    },
  });
}

export function useAudience(publicId: string | null) {
  return useQuery({
    queryKey: ["audience", publicId],
    queryFn: () => fetchAudience(publicId as string),
    enabled: publicId !== null,
  });
}

export function useCompetitiveSignals(publicId: string | null) {
  return useQuery({
    queryKey: ["competitive-signals", publicId],
    queryFn: () => fetchCompetitiveSignals(publicId as string),
    enabled: publicId !== null,
  });
}

export function useVoiceOfCustomer(publicId: string | null) {
  return useQuery({
    queryKey: ["voice-of-customer", publicId],
    queryFn: () => fetchVoiceOfCustomer(publicId as string),
    enabled: publicId !== null,
  });
}

export function useTriggerResearchRun(publicId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: ResearchRunCreate) => triggerResearchRun(publicId, payload),
    onSuccess: () => {
      // Only research-runs needs an immediate refetch, to pick up the new
      // "running" row and start polling — audience/competitive-signals/
      // voice-of-customer would just refetch empty right now (the run hasn't
      // written anything yet); AudienceTab.tsx invalidates those once the run
      // actually completes instead.
      queryClient.invalidateQueries({ queryKey: ["research-runs", publicId] });
    },
  });
}
