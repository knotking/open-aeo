import type {
  AgentRun,
  AgentRunCreate,
  AuditCategory,
  AuditMode,
  CompetitiveSignal,
  Icp,
  Identity,
  HomeOverview,
  LlmUsageSummary,
  PipelineStage,
  Positioning,
  PositioningRun,
  Property,
  PropertyCreate,
  PropertyDetail,
  PropertyOverview,
  PropertySettingsUpdate,
  PropertyTimelineEntry,
  Recommendation,
  RecommendationEvent,
  RecommendationFilters,
  ResearchRun,
  ResearchRunCreate,
  ScanUsage,
  Team,
  TeamMember,
  User,
  VocSummary,
} from "../types";
import { clearApiKey, getActiveTeamId, getActiveUserId, getApiKey, setActiveIdentity } from "../identityStore";

const BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000";

function identityHeaders(): Record<string, string> {
  // A real API key (from login, see loginRequest below) always takes
  // precedence and is sent alone — matches the backend's own precedence
  // (core/identity.py's get_current_user: X-Api-Key checked first, always
  // strict when present). The spoofable X-Open-Aeo-* headers are the local-dev
  // fallback for when no key has ever been obtained.
  const apiKey = getApiKey();
  if (apiKey !== null) return { "X-Api-Key": apiKey };

  const headers: Record<string, string> = {};
  const userId = getActiveUserId();
  const teamId = getActiveTeamId();
  if (userId !== null) headers["X-Open-Aeo-User-Id"] = String(userId);
  if (teamId !== null) headers["X-Open-Aeo-Team-Id"] = String(teamId);
  return headers;
}

async function request<T>(path: string, init?: RequestInit, isRetry = false): Promise<T> {
  const headers: Record<string, string> = { "Content-Type": "application/json", ...identityHeaders() };

  const res = await fetch(`${BASE_URL}${path}`, {
    ...init,
    headers: { ...headers, ...(init?.headers as Record<string, string> | undefined) },
  });
  if (!res.ok) {
    const body = await res.text();
    // An API key that's been revoked/expired (e.g. superseded by a later
    // login — see backend's authenticate_user docstring) gets a real 401.
    // Clear it so the LoginGate re-renders into the login form instead of
    // silently retrying with a dead key forever.
    if (res.status === 401 && getApiKey() !== null) {
      clearApiKey();
      throw new Error("Session expired — please log in again.");
    }
    // A stored user/team id that no longer exists on the backend (e.g. after a dev
    // DB reset — this is the no-API-key local-dev path) shows up as either a
    // 403 (resolve_team: "not a member of this team") or a 404 (resolve_user: "user
    // not found") — never a legitimate permission/not-found check in this app (no
    // real auth exists to enforce one in this mode). Self-heal once: drop the stale
    // identity and retry with none, which resolves to the backend's own
    // default-bootstrap identity — same recovery a manual "clear localStorage and
    // refresh" would produce, just automatic. The 404 case is scoped to the exact
    // "user not found" body so an unrelated 404 (a real missing recommendation/
    // property) doesn't silently clear a still-valid identity.
    const hasStaleIdentity = getActiveUserId() !== null || getActiveTeamId() !== null;
    const isStaleIdentity404 = res.status === 404 && body.includes("user not found");
    if (!isRetry && hasStaleIdentity && (res.status === 403 || isStaleIdentity404)) {
      setActiveIdentity(null, null);
      return request<T>(path, init, true);
    }
    throw new Error(`${init?.method ?? "GET"} ${path} failed (${res.status}): ${body}`);
  }
  // A 204 has no body — res.json() throws on it ("Unexpected end of JSON
  // input"). Pre-existing bug this fixes for every void-returning caller
  // (removeTeamMember, unshareProperty), not just the new share endpoints.
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

export function login(email: string, password: string): Promise<{ api_key: string }> {
  return request("/api/auth/login", { method: "POST", body: JSON.stringify({ email, password }) });
}

export function fetchRecommendations(filters: RecommendationFilters): Promise<Recommendation[]> {
  const params = new URLSearchParams();
  if (filters.surface) params.set("surface", filters.surface);
  if (filters.signal_type) params.set("signal_type", filters.signal_type);
  if (filters.status) params.set("status", filters.status);
  if (filters.priority) params.set("priority", filters.priority);
  if (filters.estimated_effort) params.set("estimated_effort", filters.estimated_effort);
  if (filters.domain) params.set("domain", filters.domain);
  const qs = params.toString();
  return request(`/api/recommendations${qs ? `?${qs}` : ""}`);
}

export function fetchDomains(): Promise<string[]> {
  return request("/api/recommendations/domains");
}

export function fetchPipelineStages(): Promise<PipelineStage[]> {
  return request("/api/pipeline-stages");
}

export function fetchRecommendationEvents(id: number): Promise<RecommendationEvent[]> {
  return request(`/api/recommendations/${id}/events`);
}

export function patchRecommendation(
  id: number,
  patch: { status?: string; priority?: string },
): Promise<Recommendation> {
  return request(`/api/recommendations/${id}`, {
    method: "PATCH",
    body: JSON.stringify(patch),
  });
}

export function fetchRuns(): Promise<AgentRun[]> {
  return request("/api/runs");
}

export function createRun(payload: AgentRunCreate): Promise<AgentRun> {
  return request("/api/runs", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function fetchAuditModes(): Promise<AuditMode[]> {
  return request("/api/audits/modes");
}

export function fetchAuditCategories(): Promise<AuditCategory[]> {
  return request("/api/audits/categories");
}

// --- Identity / teams / properties (multi-tenancy) ---

export function fetchIdentity(): Promise<Identity> {
  return request("/api/identity");
}

export function fetchUsers(): Promise<User[]> {
  return request("/api/users");
}

export function fetchTeams(): Promise<Team[]> {
  return request("/api/teams");
}

export function createTeam(name: string): Promise<Team> {
  return request("/api/teams", { method: "POST", body: JSON.stringify({ name }) });
}

export function fetchTeamMembers(teamId: number): Promise<TeamMember[]> {
  return request(`/api/teams/${teamId}/members`);
}

export function addTeamMember(teamId: number, email: string, role: string): Promise<TeamMember> {
  return request(`/api/teams/${teamId}/members`, {
    method: "POST",
    body: JSON.stringify({ email, role }),
  });
}

export function removeTeamMember(teamId: number, userId: number): Promise<void> {
  return request(`/api/teams/${teamId}/members/${userId}`, { method: "DELETE" });
}

export function fetchProperties(): Promise<Property[]> {
  return request("/api/properties");
}

export function fetchProperty(publicId: string): Promise<PropertyDetail> {
  return request(`/api/properties/${publicId}`);
}

export function createProperty(payload: PropertyCreate): Promise<PropertyDetail> {
  return request("/api/properties", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function fetchPropertyTimeline(publicId: string): Promise<PropertyTimelineEntry[]> {
  return request(`/api/properties/${publicId}/timeline`);
}

export function fetchPropertyOverview(publicId: string): Promise<PropertyOverview> {
  return request(`/api/properties/${publicId}/overview`);
}

export function updatePropertySettings(publicId: string, payload: PropertySettingsUpdate): Promise<PropertyDetail> {
  return request(`/api/properties/${publicId}/settings`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function fetchHomeOverview(): Promise<HomeOverview> {
  return request("/api/home");
}

// --- LLM usage tracking ---

export function fetchScanUsage(runId: number): Promise<ScanUsage> {
  return request(`/api/scans/${runId}/usage`);
}

export function fetchLlmUsageSummary(userId?: number): Promise<LlmUsageSummary> {
  const qs = userId !== undefined ? `?user_id=${userId}` : "";
  return request(`/api/admin/llm-usage${qs}`);
}

// --- Grounding Loop (Research & Intelligence / Target Audience) ---

export function triggerResearchRun(publicId: string, payload: ResearchRunCreate): Promise<ResearchRun> {
  return request(`/api/properties/${publicId}/research`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function fetchResearchRuns(publicId: string): Promise<ResearchRun[]> {
  return request(`/api/properties/${publicId}/research/runs`);
}

export function fetchResearchRun(publicId: string, researchRunId: number): Promise<ResearchRun> {
  return request(`/api/properties/${publicId}/research/runs/${researchRunId}`);
}

export function fetchAudience(publicId: string): Promise<Icp[]> {
  return request(`/api/properties/${publicId}/research/audience`);
}

export function fetchCompetitiveSignals(publicId: string): Promise<CompetitiveSignal[]> {
  return request(`/api/properties/${publicId}/research/competitive-signals`);
}

export function fetchVoiceOfCustomer(publicId: string): Promise<VocSummary | null> {
  return request(`/api/properties/${publicId}/research/voice-of-customer`);
}

// --- Positioning & Messaging ---

export function triggerPositioningRun(publicId: string): Promise<PositioningRun> {
  return request(`/api/properties/${publicId}/positioning`, { method: "POST", body: JSON.stringify({}) });
}

export function fetchPositioningRuns(publicId: string): Promise<PositioningRun[]> {
  return request(`/api/properties/${publicId}/positioning/runs`);
}

export function fetchPositioningRun(publicId: string, positioningRunId: number): Promise<PositioningRun> {
  return request(`/api/properties/${publicId}/positioning/runs/${positioningRunId}`);
}

export function fetchCurrentPositioning(publicId: string): Promise<Positioning | null> {
  return request(`/api/properties/${publicId}/positioning`);
}

export function fetchPositioningHistory(publicId: string): Promise<Positioning[]> {
  return request(`/api/properties/${publicId}/positioning/history`);
}

export function shareProperty(publicId: string, teamId: number): Promise<void> {
  return request(`/api/properties/${publicId}/shares`, {
    method: "POST",
    body: JSON.stringify({ team_id: teamId }),
  });
}

export function unshareProperty(publicId: string, teamId: number): Promise<void> {
  return request(`/api/properties/${publicId}/shares/${teamId}`, { method: "DELETE" });
}

// --- Reports ---
// Report endpoints return a standalone HTML document (or JSON, via ?format=json) —
// meant to be opened/printed/shared on its own, not rendered inside the SPA. A plain
// `<a href>` won't carry the X-Open-Aeo-User-Id/Team-Id headers the API needs, so
// openReport() fetches with those headers and opens the response as a blob URL in a
// new tab instead.

export function agentRunReportPath(runId: number): string {
  return `/api/runs/${runId}/report`;
}

export function auditRunReportPath(runId: number): string {
  return `/api/audits/${runId}/report`;
}

export function propertyReportPath(publicId: string): string {
  return `/api/properties/${publicId}/report`;
}

export async function openReport(path: string, isRetry = false): Promise<void> {
  const res = await fetch(`${BASE_URL}${path}`, { headers: identityHeaders() });
  if (!res.ok) {
    const body = await res.text();
    // Same stale-identity self-heal as request() above — this fetch bypasses that
    // shared helper (it needs the raw Response for blob(), not parsed JSON), so the
    // same recovery is duplicated here rather than shared.
    const hasStaleIdentity = getActiveUserId() !== null || getActiveTeamId() !== null;
    const isStaleIdentity404 = res.status === 404 && body.includes("user not found");
    if (!isRetry && hasStaleIdentity && (res.status === 403 || isStaleIdentity404)) {
      setActiveIdentity(null, null);
      return openReport(path, true);
    }
    throw new Error(`GET ${path} failed (${res.status}): ${body}`);
  }
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  window.open(url, "_blank");
  // Give the new tab time to load the blob before revoking it.
  setTimeout(() => URL.revokeObjectURL(url), 60_000);
}

// Unlike everything above, the resulting URL needs no identity headers at
// all to view (backend/open_aeo/api/public.py) — that's the entire point.
// Minting is idempotent (backend re-returns the same token), so this is
// safe to call every time the Share control opens rather than caching
// whether a link already exists.
export function createScanShareLink(runId: number): Promise<{ token: string; url: string }> {
  return request(`/api/scans/${runId}/share`, { method: "POST" });
}

export function revokeScanShareLink(runId: number): Promise<void> {
  return request(`/api/scans/${runId}/share`, { method: "DELETE" });
}
