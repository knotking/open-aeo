/** Plain (non-React) module holding the "acting as" identity — which user/team
 * every API request is scoped to — and, separately, a real API key when one's
 * been obtained via login. Kept outside React so api/client.ts (a plain fetch
 * wrapper) can read it without depending on a component tree; hooks/useIdentity.tsx
 * wraps this with useSyncExternalStore for components that need to re-render on change.
 *
 * Two mechanisms, same as backend/open_aeo/core/identity.py's docstring describes:
 * the user/team headers are a spoofable local-dev convenience (no login,
 * data segmentation only); the API key, when present, is real auth and is
 * always sent and always honored regardless of which backend this points at
 * (see api/client.ts's identityHeaders — X-Api-Key takes precedence). Both are
 * persisted in localStorage so they survive a refresh.
 */

const USER_KEY = "open-aeo.activeUserId";
const TEAM_KEY = "open-aeo.activeTeamId";
const API_KEY_KEY = "open-aeo.apiKey";
const API_KEY_EMAIL_KEY = "open-aeo.apiKeyEmail";

type Listener = () => void;
const listeners = new Set<Listener>();

export function getActiveUserId(): number | null {
  const v = localStorage.getItem(USER_KEY);
  return v ? Number(v) : null;
}

export function getActiveTeamId(): number | null {
  const v = localStorage.getItem(TEAM_KEY);
  return v ? Number(v) : null;
}

export function setActiveIdentity(userId: number | null, teamId: number | null): void {
  if (userId === null) localStorage.removeItem(USER_KEY);
  else localStorage.setItem(USER_KEY, String(userId));

  if (teamId === null) localStorage.removeItem(TEAM_KEY);
  else localStorage.setItem(TEAM_KEY, String(teamId));

  listeners.forEach((l) => l());
}

export function getApiKey(): string | null {
  return localStorage.getItem(API_KEY_KEY);
}

export function getApiKeyEmail(): string | null {
  return localStorage.getItem(API_KEY_EMAIL_KEY);
}

/** email is display-only (shown next to "Log out") — never sent anywhere,
 * the key itself is the credential. */
export function setApiKey(key: string, email: string): void {
  localStorage.setItem(API_KEY_KEY, key);
  localStorage.setItem(API_KEY_EMAIL_KEY, email);
  listeners.forEach((l) => l());
}

export function clearApiKey(): void {
  localStorage.removeItem(API_KEY_KEY);
  localStorage.removeItem(API_KEY_EMAIL_KEY);
  listeners.forEach((l) => l());
}

export function subscribeIdentity(listener: Listener): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}
