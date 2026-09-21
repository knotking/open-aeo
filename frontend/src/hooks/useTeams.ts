import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { addTeamMember, createTeam, fetchTeamMembers, removeTeamMember } from "../api/client";

export function useTeamMembers(teamId: number | null) {
  return useQuery({
    queryKey: ["team-members", teamId],
    queryFn: () => fetchTeamMembers(teamId as number),
    enabled: teamId !== null,
  });
}

export function useCreateTeam() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (name: string) => createTeam(name),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["teams"] });
    },
  });
}

export function useAddTeamMember(teamId: number) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ email, role }: { email: string; role: string }) => addTeamMember(teamId, email, role),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["team-members", teamId] });
    },
  });
}

export function useRemoveTeamMember(teamId: number) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (userId: number) => removeTeamMember(teamId, userId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["team-members", teamId] });
    },
  });
}
