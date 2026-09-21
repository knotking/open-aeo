import { useCallback, useSyncExternalStore } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { fetchIdentity, fetchTeams, login } from "../api/client";
import {
  clearApiKey,
  getActiveTeamId,
  getActiveUserId,
  getApiKey,
  getApiKeyEmail,
  setActiveIdentity,
  setApiKey,
  subscribeIdentity,
} from "../identityStore";

/** The "acting as" identity driving every API call's X-Open-Aeo-User-Id/Team-Id
 * headers (see identityStore.ts). Re-renders subscribers when setIdentity changes
 * it — no Context provider needed since the underlying store lives outside React. */
export function useIdentity() {
  const userId = useSyncExternalStore(subscribeIdentity, getActiveUserId);
  const teamId = useSyncExternalStore(subscribeIdentity, getActiveTeamId);
  const queryClient = useQueryClient();

  const setIdentity = useCallback(
    (nextUserId: number | null, nextTeamId: number | null) => {
      setActiveIdentity(nextUserId, nextTeamId);
      // Every query keyed by team-scoped data needs to be refetched under the new
      // identity — simplest correct option is to drop everything rather than track
      // which queries are identity-sensitive (effectively all of them are).
      queryClient.invalidateQueries();
    },
    [queryClient],
  );

  return { userId, teamId, setIdentity };
}

/** Real API-key auth (see identityStore.ts, api/client.ts's identityHeaders) —
 * separate from useIdentity above, which is the spoofable local-dev header
 * mechanism. A real deployment needs this; local dev never has to touch it. */
export function useAuth() {
  const apiKey = useSyncExternalStore(subscribeIdentity, getApiKey);
  const email = useSyncExternalStore(subscribeIdentity, getApiKeyEmail);
  const queryClient = useQueryClient();

  const loginWithPassword = useCallback(
    async (loginEmail: string, password: string) => {
      const { api_key } = await login(loginEmail, password);
      setApiKey(api_key, loginEmail);
      queryClient.invalidateQueries();
    },
    [queryClient],
  );

  const loginWithApiKey = useCallback(
    async (key: string) => {
      // Store first so identityHeaders() (api/client.ts) picks it up and sends
      // it on the fetchIdentity call below — this doubles as validating the
      // key. A bad key 401s and request()'s existing "clear key on 401 while
      // one is active" logic cleans up automatically.
      setApiKey(key, "");
      const identity = await fetchIdentity();
      setApiKey(key, identity.user.email);
      queryClient.invalidateQueries();
    },
    [queryClient],
  );

  const logout = useCallback(() => {
    clearApiKey();
    queryClient.invalidateQueries();
  }, [queryClient]);

  return { apiKey, email, isLoggedIn: apiKey !== null, loginWithPassword, loginWithApiKey, logout };
}

export function useMyTeams() {
  return useQuery({ queryKey: ["teams", "mine"], queryFn: fetchTeams });
}
