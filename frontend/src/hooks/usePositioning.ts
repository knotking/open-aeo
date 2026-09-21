import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  fetchCurrentPositioning,
  fetchPositioningHistory,
  fetchPositioningRuns,
  triggerPositioningRun,
} from "../api/client";

export function usePositioningRuns(publicId: string | null) {
  return useQuery({
    queryKey: ["positioning-runs", publicId],
    queryFn: () => fetchPositioningRuns(publicId as string),
    enabled: publicId !== null,
    // Poll while a positioning run is in flight, same reasoning as useResearchRuns.
    refetchInterval: (query) => {
      const runs = query.state.data;
      const hasActiveRun = runs?.some((run) => run.status === "running");
      return hasActiveRun ? 2000 : false;
    },
  });
}

export function useCurrentPositioning(publicId: string | null) {
  return useQuery({
    queryKey: ["positioning", publicId],
    queryFn: () => fetchCurrentPositioning(publicId as string),
    enabled: publicId !== null,
  });
}

export function usePositioningHistory(publicId: string | null) {
  return useQuery({
    queryKey: ["positioning-history", publicId],
    queryFn: () => fetchPositioningHistory(publicId as string),
    enabled: publicId !== null,
  });
}

export function useTriggerPositioningRun(publicId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => triggerPositioningRun(publicId),
    onSuccess: () => {
      // Only positioning-runs needs an immediate refetch, to pick up the new
      // "running" row and start polling — positioning/positioning-history would
      // just refetch the same (still-current) data right now; PositioningTab.tsx
      // invalidates those once the run actually completes instead.
      queryClient.invalidateQueries({ queryKey: ["positioning-runs", publicId] });
    },
  });
}
