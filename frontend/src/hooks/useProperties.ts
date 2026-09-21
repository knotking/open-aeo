import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  createProperty,
  fetchProperties,
  fetchProperty,
  fetchPropertyOverview,
  fetchPropertyTimeline,
  shareProperty,
  unshareProperty,
  updatePropertySettings,
} from "../api/client";
import type { PropertyCreate, PropertySettingsUpdate } from "../types";

export function useProperties() {
  return useQuery({ queryKey: ["properties"], queryFn: fetchProperties });
}

export function useCreateProperty() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: PropertyCreate) => createProperty(payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["properties"] });
      queryClient.invalidateQueries({ queryKey: ["home-overview"] });
    },
  });
}

export function useProperty(publicId: string | null) {
  return useQuery({
    queryKey: ["property", publicId],
    queryFn: () => fetchProperty(publicId as string),
    enabled: publicId !== null,
  });
}

export function usePropertyTimeline(publicId: string | null) {
  return useQuery({
    queryKey: ["property-timeline", publicId],
    queryFn: () => fetchPropertyTimeline(publicId as string),
    enabled: publicId !== null,
  });
}

export function usePropertyOverview(publicId: string | null) {
  return useQuery({
    queryKey: ["property-overview", publicId],
    queryFn: () => fetchPropertyOverview(publicId as string),
    enabled: publicId !== null,
  });
}

export function useShareProperty(publicId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (teamId: number) => shareProperty(publicId, teamId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["property", publicId] });
      queryClient.invalidateQueries({ queryKey: ["properties"] });
    },
  });
}

export function useUpdatePropertySettings(publicId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: PropertySettingsUpdate) => updatePropertySettings(publicId, payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["property", publicId] });
    },
  });
}

export function useUnshareProperty(publicId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (teamId: number) => unshareProperty(publicId, teamId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["property", publicId] });
      queryClient.invalidateQueries({ queryKey: ["properties"] });
    },
  });
}
