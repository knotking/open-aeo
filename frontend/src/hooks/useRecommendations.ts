import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { fetchDomains, fetchRecommendationEvents, fetchRecommendations, patchRecommendation } from "../api/client";
import type { RecommendationFilters } from "../types";

export function useRecommendations(filters: RecommendationFilters) {
  return useQuery({
    queryKey: ["recommendations", filters],
    queryFn: () => fetchRecommendations(filters),
  });
}

export function useDomains() {
  return useQuery({
    queryKey: ["domains"],
    queryFn: fetchDomains,
  });
}

export function useRecommendationEvents(id: number | null) {
  return useQuery({
    queryKey: ["recommendation-events", id],
    queryFn: () => fetchRecommendationEvents(id as number),
    enabled: id !== null,
  });
}

export function usePatchRecommendation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, patch }: { id: number; patch: { status?: string; priority?: string } }) =>
      patchRecommendation(id, patch),
    onSuccess: (_data, variables) => {
      queryClient.invalidateQueries({ queryKey: ["recommendations"] });
      queryClient.invalidateQueries({ queryKey: ["recommendation-events", variables.id] });
    },
  });
}
