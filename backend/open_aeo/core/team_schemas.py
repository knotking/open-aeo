"""Pydantic request/response models for teams, users, and properties (the
analyzed-domain entity) — kept separate from core/schemas.py since that file is
scoped to the AEO agent's recommendation/run surface."""

import datetime as dt

from pydantic import BaseModel

from open_aeo.audit.schemas import AuditRunDetailOut


class UserOut(BaseModel):
    id: int
    email: str
    display_name: str
    created_at: dt.datetime
    # System-wide admin/member — see core/models.py's User.role docstring.
    # Defaulted here only so pre-existing callers that never set it don't
    # break; every real user dict from service.py now always includes it.
    role: str = "member"


class TeamOut(BaseModel):
    id: int
    name: str
    slug: str
    created_at: dt.datetime


class TeamCreate(BaseModel):
    name: str


class TeamMemberOut(BaseModel):
    user_id: int
    email: str
    display_name: str
    role: str
    joined_at: dt.datetime


class TeamMemberAdd(BaseModel):
    email: str
    display_name: str | None = None
    role: str = "member"


class IdentityOut(BaseModel):
    user: UserOut
    teams: list[TeamOut]
    active_team_id: int | None = None


class PropertyOut(BaseModel):
    public_id: str
    team_id: int
    company_name: str
    company_domain: str
    created_by_user_id: int
    created_at: dt.datetime
    access: str  # "owned" | "shared"
    schedule_frequency: str  # "manual" | "daily" | "weekly" | "monthly" — stored preference only, no scheduler reads it yet
    category_weight_overrides: dict[str, float] | None = None
    # Fetched once at registration (open_aeo.core.site_metadata) — best-effort, so
    # all three are None for a domain that wasn't reachable at the time.
    site_title: str | None = None
    site_description: str | None = None
    favicon_url: str | None = None


class PropertyShareOut(BaseModel):
    team_id: int
    shared_at: dt.datetime


class PropertyDetailOut(PropertyOut):
    shares: list[PropertyShareOut] = []


class PropertyCreate(BaseModel):
    """Registration only — deliberately just identity, no scan options (mode,
    schedule, competitors all live on Scans/Settings, not here)."""

    company_name: str
    company_domain: str


class PropertySettingsUpdate(BaseModel):
    schedule_frequency: str | None = None
    category_weight_overrides: dict[str, float] | None = None


class PropertyTimelineEntryOut(BaseModel):
    kind: str  # "aeo_run" | "audit_run"
    id: int
    timestamp: dt.datetime
    status: str | None = None
    summary: dict | None = None
    mode: str | None = None
    overall_score: float | None = None
    overall_verdict: str | None = None
    # Set on "aeo_run" entries when an Audit Framework run was triggered alongside it
    # (see agent/run.py) — the linked run's headline result, so the timeline shows one
    # unified entry instead of needing a second lookup.
    audit_run_id: int | None = None
    audit_overall_score: float | None = None
    audit_overall_verdict: str | None = None


class PropertyShareCreate(BaseModel):
    team_id: int


# --- Property overview dashboard ---


class CategoryTrendOut(BaseModel):
    name: str
    weight: float
    scores: list[float]  # oldest -> newest, one per recent AuditRun that measured it


class AttentionPreviewOut(BaseModel):
    id: int
    title: str


class AttentionBucketOut(BaseModel):
    count: int
    preview: list[AttentionPreviewOut]


class OverviewInsightOut(BaseModel):
    message: str
    focus_category_id: str
    focus_category_name: str


class CategoryDriftOut(BaseModel):
    category_id: str
    name: str
    previous_score: float
    current_score: float
    delta: float


class CitationChangeOut(BaseModel):
    question: str
    engine: str
    kind: str  # citation_gained|citation_lost|mention_gained|mention_lost
    previous: dict
    current: dict


class PropertyDriftOut(BaseModel):
    category_deltas: list[CategoryDriftOut]
    citation_changes: list[CitationChangeOut]


class PropertyOverviewOut(BaseModel):
    property: PropertyOut
    latest_audit: AuditRunDetailOut | None
    category_trend: dict[str, CategoryTrendOut]
    needs_attention: dict[str, AttentionBucketOut]  # keyed by priority: critical|high|medium|low
    recent_runs: list[PropertyTimelineEntryOut]
    insight: OverviewInsightOut | None
    # None when fewer than 2 AuditRuns exist for this property yet — nothing to
    # diff against (see core/drift.py).
    drift: PropertyDriftOut | None
    generated_at: dt.datetime


# --- Home dashboard (cross-property rollup) ---


class VerdictDistributionOut(BaseModel):
    pass_excellent: int
    pass_good: int
    warning: int
    fail: int
    critical: int
    not_yet_audited: int


class PropertySummaryOut(BaseModel):
    public_id: str
    company_name: str
    company_domain: str
    access: str
    latest_score: float | None
    latest_verdict: str | None


class HomeAttentionPreviewOut(BaseModel):
    id: int
    title: str
    company_domain: str
    property_public_id: str


class HomeAttentionBucketOut(BaseModel):
    count: int
    preview: list[HomeAttentionPreviewOut]


class HomeActivityEntryOut(PropertyTimelineEntryOut):
    company_domain: str
    property_public_id: str


class HomeInsightOut(BaseModel):
    message: str
    focus_property_public_id: str | None
    focus_property_domain: str | None


class HomeOverviewOut(BaseModel):
    property_count: int
    average_score: float | None
    average_verdict: str | None
    verdict_distribution: VerdictDistributionOut
    properties: list[PropertySummaryOut]
    needs_attention: dict[str, HomeAttentionBucketOut]  # keyed by priority: critical|high|medium|low
    recent_activity: list[HomeActivityEntryOut]
    insight: HomeInsightOut | None
    generated_at: dt.datetime
