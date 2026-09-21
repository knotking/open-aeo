export type Surface = "content" | "technical_seo" | "structured_data" | "entity_optimization";
export type SignalType = "discoverability" | "citation_rate" | "authority";
export type Priority = "critical" | "high" | "medium" | "low";
export type Effort = "S" | "M" | "L";
export type RecommendationStatus = "pending" | "approved" | "dismissed";
export type RunStatus = "running" | "completed" | "failed";

// The one evidence key Open AEO itself populates deterministically (see
// backend/open_aeo/agent/tools/recommendation_writer.py) — a same-run sample count
// of how many buyer questions this recommendation's signal_type gap shows up in,
// not a market-size or revenue estimate. Other evidence keys stay untyped since
// the LLM-authored recommendation-writer stage can add whatever else is relevant.
export interface RecommendationReach {
  gap_count: number;
  total_count: number;
  example_questions: string[];
}

export interface Recommendation {
  id: number;
  property_id: number;
  company_domain: string;
  surface: Surface;
  signal_type: SignalType;
  title: string;
  description: string;
  rationale: string;
  priority: Priority;
  estimated_effort: Effort;
  status: RecommendationStatus;
  evidence: (Record<string, unknown> & { reach?: RecommendationReach }) | null;
  source_run_id: number;
  created_at: string;
  updated_at: string;
}

export interface RecommendationEvent {
  id: number;
  recommendation_id: number;
  event_type: "created" | "status_changed" | "priority_changed";
  actor: "agent" | "human";
  previous_value: Record<string, unknown> | null;
  new_value: Record<string, unknown> | null;
  created_at: string;
}

export interface BrandSentimentSummary {
  positive_pct: number;
  neutral_pct: number;
  negative_pct: number;
  classified_count: number;
}

export interface VisibilityLeaderboardEntry {
  name: string;
  is_brand: boolean;
  visibility_pct: number;
}

// Mirrors compute_scores' return shape (backend/open_aeo/agent/tools/audit_scoring.py).
// A running/not-yet-scored AgentRun has summary: null or {}, not a partial shape of
// this interface — callers already guard on summary being present before reading it.
export interface AgentRunSummary {
  discoverability: number;
  citation_rate: number;
  authority: number;
  brand_sentiment: BrandSentimentSummary;
  visibility_leaderboard: VisibilityLeaderboardEntry[];
  total_findings: number;
  recommendations_written: number;
}

export interface AgentRun {
  id: number;
  team_id: number;
  property_id: number;
  trigger: "cli" | "api";
  status: RunStatus;
  company_name: string;
  company_domain: string;
  competitors: string[];
  question_count: number;
  engines: string[];
  current_stage: string | null;
  summary: AgentRunSummary | null;
  error: string | null;
  started_at: string;
  completed_at: string | null;
  // The Audit Framework run triggered as this run's synthetic final stage (see
  // backend/open_aeo/agent/run.py) — set once that stage completes.
  audit_run_id: number | null;
}

export interface RecommendationFilters {
  surface?: Surface;
  signal_type?: SignalType;
  status?: RecommendationStatus;
  priority?: Priority;
  estimated_effort?: Effort;
  domain?: string;
}

export interface PipelineStage {
  key: string;
  label: string;
}

export interface AgentRunCreate {
  company_name: string;
  company_domain: string;
  competitors: string[];
  question_count: number;
  audit_mode: string;
}

// --- Audit framework (backend/open_aeo/audit/) ---

export type AuditVerdict = "pass_excellent" | "pass_good" | "warning" | "fail" | "critical" | "not_assessed";

export interface AuditMode {
  id: string;
  name: string;
  target_time_seconds: number | null;
  max_pages: number | null;
  js_rendering: boolean;
  tiers_included: string[];
}

export interface AuditCategory {
  id: string;
  name: string;
  weight: number;
  check_count: number;
}

export interface AuditCheckResult {
  check_id: string;
  raw_value: unknown;
  score: number | null;
  skipped: boolean;
  skip_reason: string | null;
}

export interface AuditCategoryScore {
  category_id: string;
  category_name: string;
  weight: number;
  score: number;
  verdict: AuditVerdict;
  not_assessed: boolean;
  check_results: AuditCheckResult[];
}

export interface AuditRecommendation {
  check_id: string;
  category_id: string;
  title: string;
  severity: "critical" | "high" | "medium" | "low";
  score: number;
  root_cause: string;
  business_impact: string;
  how_to_fix: string;
  estimated_effort: "S" | "M" | "L";
  expected_score_gain_check: number;
  expected_category_score_gain: number;
  expected_ai_visibility_gain: string;
}

// --- Teams, users, properties (multi-tenancy) ---

export interface User {
  id: number;
  email: string;
  display_name: string;
  created_at: string;
}

export interface Team {
  id: number;
  name: string;
  slug: string;
  created_at: string;
}

export interface TeamMember {
  user_id: number;
  email: string;
  display_name: string;
  role: "owner" | "admin" | "member";
  joined_at: string;
}

export interface Identity {
  user: User;
  teams: Team[];
  active_team_id: number | null;
}

export type PropertyAccess = "owned" | "shared";

export type ScheduleFrequency = "manual" | "daily" | "weekly" | "monthly";

export interface Property {
  id?: number;
  public_id: string;
  team_id: number;
  company_name: string;
  company_domain: string;
  created_by_user_id: number;
  created_at: string;
  access: PropertyAccess;
  // Stored preference only — no scheduler reads this yet, see backend/open_aeo/core/models.py.
  schedule_frequency: ScheduleFrequency;
  category_weight_overrides: Record<string, number> | null;
  // Fetched once at registration (best-effort — null if the domain wasn't
  // reachable at the time), see backend/open_aeo/core/site_metadata.py.
  site_title: string | null;
  site_description: string | null;
  favicon_url: string | null;
}

export interface PropertyShare {
  team_id: number;
  shared_at: string;
}

export interface PropertyDetail extends Property {
  shares: PropertyShare[];
}

export interface PropertyCreate {
  company_name: string;
  company_domain: string;
}

export interface PropertySettingsUpdate {
  schedule_frequency?: ScheduleFrequency;
  category_weight_overrides?: Record<string, number>;
}

export interface PropertyTimelineEntry {
  kind: "aeo_run" | "audit_run";
  id: number;
  timestamp: string;
  status?: RunStatus | null;
  summary?: AgentRunSummary | null;
  mode?: string | null;
  overall_score?: number | null;
  overall_verdict?: AuditVerdict | null;
  // Set on "aeo_run" entries when an Audit Framework run was triggered alongside it
  // (the normal case now) — its headline result, folded into this one entry instead
  // of a separate timeline row.
  audit_run_id?: number | null;
  audit_overall_score?: number | null;
  audit_overall_verdict?: AuditVerdict | null;
}

// --- Property overview dashboard ---

export interface CategoryScoreSummary {
  id: string;
  name: string;
  score: number;
  verdict: AuditVerdict;
  weight: number;
}

// Mirrors AuditRunDetailOut — the flat persisted shape (category_scores is a
// lightweight per-category summary; check_results/recommendations are flat, not
// nested under their category), distinct from the backend's nested
// AuditResultOut/`categories[].check_results[]` shape (POST /api/audits' response),
// which has no dedicated frontend type since nothing here consumes it as a whole.
export interface PropertyOverviewAuditRun {
  id: number;
  team_id: number;
  property_id: number;
  company_name: string;
  company_domain: string;
  competitors: string[];
  mode: string;
  overall_score: number;
  overall_verdict: AuditVerdict;
  category_scores: CategoryScoreSummary[];
  check_results: AuditCheckResult[];
  recommendations: AuditRecommendation[];
  created_at: string;
}

export interface CategoryTrend {
  name: string;
  weight: number;
  scores: number[]; // oldest -> newest
}

export interface AttentionPreview {
  id: number;
  title: string;
  // Set on the Home dashboard's cross-property buckets (which property this item
  // belongs to); omitted on the single-property overview's buckets, where it'd be
  // redundant with the page itself.
  company_domain?: string;
  property_public_id?: string;
}

export interface AttentionBucket {
  count: number;
  preview: AttentionPreview[];
}

export type AttentionPriority = "critical" | "high" | "medium" | "low";

export interface OverviewInsight {
  message: string;
  focus_category_id: string;
  focus_category_name: string;
}

export interface CategoryDrift {
  category_id: string;
  name: string;
  previous_score: number;
  current_score: number;
  delta: number;
}

export type CitationChangeKind = "citation_gained" | "citation_lost" | "mention_gained" | "mention_lost";

export interface CitationChange {
  question: string;
  engine: string;
  kind: CitationChangeKind;
  previous: Record<string, unknown>;
  current: Record<string, unknown>;
}

export interface PropertyDrift {
  category_deltas: CategoryDrift[];
  citation_changes: CitationChange[];
}

export interface PropertyOverview {
  property: Property;
  latest_audit: PropertyOverviewAuditRun | null;
  category_trend: Record<string, CategoryTrend>;
  needs_attention: Record<AttentionPriority, AttentionBucket>;
  recent_runs: PropertyTimelineEntry[];
  insight: OverviewInsight | null;
  // Null when fewer than 2 scans exist yet for this property — nothing to diff.
  drift: PropertyDrift | null;
  generated_at: string;
}

// --- Grounding Loop (Research & Intelligence / Target Audience) ---

export interface ResearchRun {
  id: number;
  team_id: number;
  property_id: number;
  trigger: "cli" | "api";
  status: RunStatus;
  competitors: string[];
  current_stage: string | null;
  summary: Record<string, unknown> | null;
  error: string | null;
  started_at: string;
  completed_at: string | null;
}

export interface ResearchRunCreate {
  competitors: string[];
}

export interface Persona {
  id: number;
  icp_id: number;
  property_id: number;
  name: string;
  role_title: string;
  goals: string[];
  pain_points: string[];
  evidence: Record<string, unknown> | null;
  source_run_id: number;
  created_at: string;
}

export interface Icp {
  id: number;
  property_id: number;
  segment_name: string;
  description: string;
  pain_points: string[];
  evidence: Record<string, unknown> | null;
  source_run_id: number;
  created_at: string;
  personas: Persona[];
}

export type CompetitiveSignalType = "self_positioning" | "comparison_presence" | "citation_share";

export interface CompetitiveSignal {
  id: number;
  property_id: number;
  competitor_name: string;
  signal_type: CompetitiveSignalType;
  summary: string;
  source_url: string | null;
  evidence: Record<string, unknown> | null;
  source_run_id: number;
  created_at: string;
}

export interface VocAlternative {
  name: string;
  count: number;
}

export interface VocSummary {
  id: number;
  property_id: number;
  mention_count: number;
  sentiment_breakdown: { positive: number; neutral: number; negative: number };
  top_alternatives: VocAlternative[];
  recurring_themes: string[];
  source_run_id: number;
  created_at: string;
}

// --- Positioning & Messaging ---

export interface PositioningRun {
  id: number;
  team_id: number;
  property_id: number;
  trigger: "cli" | "api";
  status: RunStatus;
  current_stage: string | null;
  summary: Record<string, unknown> | null;
  error: string | null;
  started_at: string;
  completed_at: string | null;
}

export interface DifferentiationPoint {
  point: string;
  evidence: string;
}

export interface MessagingPillar {
  pillar: string;
  description: string;
  evidence: string;
}

export interface Positioning {
  id: number;
  property_id: number;
  value_proposition: string;
  differentiation_points: DifferentiationPoint[];
  messaging_pillars: MessagingPillar[];
  target_icp_id: number | null;
  generated_at_change_log_id: number;
  source_run_id: number;
  created_at: string;
  // Computed at read time — see core/service.py's get_current_positioning.
  is_stale: boolean;
}

// --- Home dashboard (cross-property rollup) ---

export interface VerdictDistribution {
  pass_excellent: number;
  pass_good: number;
  warning: number;
  fail: number;
  critical: number;
  not_yet_audited: number;
}

export interface PropertySummary {
  public_id: string;
  company_name: string;
  company_domain: string;
  access: PropertyAccess;
  latest_score: number | null;
  latest_verdict: AuditVerdict | null;
}

export interface HomeActivityEntry extends PropertyTimelineEntry {
  company_domain: string;
  property_public_id: string;
}

export interface HomeInsight {
  message: string;
  focus_property_public_id: string | null;
  focus_property_domain: string | null;
}

export interface HomeOverview {
  property_count: number;
  average_score: number | null;
  average_verdict: AuditVerdict | null;
  verdict_distribution: VerdictDistribution;
  properties: PropertySummary[];
  needs_attention: Record<AttentionPriority, AttentionBucket>;
  recent_activity: HomeActivityEntry[];
  insight: HomeInsight | null;
  generated_at: string;
}

// --- LLM usage tracking (backend/open_aeo/core/models.py's LlmUsage) ---

export type LlmProvider = "gemini" | "anthropic" | "perplexity" | "openrouter";
export type LlmUsagePurpose = "citation_check" | "sentiment_scoring" | "aeo_analyst";

export interface LlmUsageEntry {
  id: number;
  run_id: number;
  team_id: number;
  user_id: number | null;
  provider: LlmProvider;
  model: string;
  purpose: LlmUsagePurpose;
  input_tokens: number;
  output_tokens: number;
  estimated_cost_usd: number;
  created_at: string;
}

export interface ScanUsage {
  run_id: number;
  usage: LlmUsageEntry[];
  total_input_tokens: number;
  total_output_tokens: number;
  total_estimated_cost_usd: number;
}

export interface LlmUsageBucket {
  calls: number;
  input_tokens: number;
  output_tokens: number;
  estimated_cost_usd: number;
}

export interface LlmUsageSummary {
  total_calls: number;
  total_input_tokens: number;
  total_output_tokens: number;
  total_estimated_cost_usd: number;
  by_purpose: Partial<Record<LlmUsagePurpose, LlmUsageBucket>>;
  by_provider: Partial<Record<LlmProvider, LlmUsageBucket>>;
}
