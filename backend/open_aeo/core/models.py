import datetime as dt
import uuid

from sqlalchemy import JSON, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


def _now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _uuid() -> str:
    return str(uuid.uuid4())


class User(Base):
    """A person. See open_aeo.core.identity for how "current user" is resolved —
    either from a request header (local dev, unauthenticated, data segmentation
    only) or from an API key (open_aeo.core.auth, real authentication) when one
    is presented. `role` here is the system-wide admin/member split — distinct from
    TeamMembership.role below, which is a *team-scoped* owner/admin/member
    role. A platform admin and a team's own "admin" member are different axes;
    don't conflate them."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True)
    display_name: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[dt.datetime] = mapped_column(default=_now)
    # bcrypt, never stored raw — see core/auth.py. Null for a user created before
    # this column existed, or one who's only ever authenticated via a directly
    # issued API key (bootstrap admin) rather than the invite/password flow.
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # System-wide: "admin" (cross-team read, reset/delete) or "member" (own-team
    # only). Defaults to "member" — an invite always grants "member"; the first
    # admin is created out-of-band (see scripts/create_admin.py), same bootstrap
    # problem any admin/member system has.
    role: Mapped[str] = mapped_column(String(16), default="member")

    memberships: Mapped[list["TeamMembership"]] = relationship(back_populates="user")


class Team(Base):
    __tablename__ = "teams"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255))
    slug: Mapped[str] = mapped_column(String(255), unique=True)
    created_at: Mapped[dt.datetime] = mapped_column(default=_now)

    memberships: Mapped[list["TeamMembership"]] = relationship(back_populates="team")
    properties: Mapped[list["Property"]] = relationship(back_populates="team")


class TeamMembership(Base):
    __tablename__ = "team_memberships"
    __table_args__ = (UniqueConstraint("team_id", "user_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    role: Mapped[str] = mapped_column(String(16))  # owner|admin|member
    created_at: Mapped[dt.datetime] = mapped_column(default=_now)

    team: Mapped["Team"] = relationship(back_populates="memberships")
    user: Mapped["User"] = relationship(back_populates="memberships")


class ApiKey(Base):
    """A caller's credential — see core/auth.py for generation/hashing and
    core/identity.py for how a request resolves one. `key_hash` (SHA-256, not
    bcrypt: this is a high-entropy generated token, not a low-entropy human
    password, so a fast hash is the right tool — bcrypt's deliberate slowness
    exists to resist brute-forcing a *guessable* secret, which a 32-byte random
    token already isn't) is what's stored; the raw key is shown to its owner
    exactly once, at issuance, and never persisted anywhere in recoverable
    form. `revoked_at` rather than deleting the row: a revoked key still needs
    to exist for audit-log/usage-history purposes."""

    __tablename__ = "api_keys"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    key_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[dt.datetime] = mapped_column(default=_now)
    revoked_at: Mapped[dt.datetime | None] = mapped_column(nullable=True)

    user: Mapped["User"] = relationship()


class Invite(Base):
    """A pending invitation to join a team — see core/auth.py for token
    generation/hashing, api/auth_routes.py for the create/accept endpoints.
    `token_hash` follows the same "never store the raw secret" reasoning as
    ApiKey.key_hash above. `role` is the *team-scoped* role (TeamMembership.
    role) granted on accept, not the system-wide User.role — an invite can
    only ever create a "member"-role User; there's no invite-your-way-to-
    platform-admin path, deliberately (see User.role's own docstring)."""

    __tablename__ = "invites"

    id: Mapped[int] = mapped_column(primary_key=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id"))
    email: Mapped[str] = mapped_column(String(255))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    role: Mapped[str] = mapped_column(String(16), default="member")
    created_at: Mapped[dt.datetime] = mapped_column(default=_now)
    accepted_at: Mapped[dt.datetime | None] = mapped_column(nullable=True)
    revoked_at: Mapped[dt.datetime | None] = mapped_column(nullable=True)

    team: Mapped["Team"] = relationship()


class Property(Base):
    """The thing a team monitors: one row per company domain a team analyzes.
    `public_id` is the stable, uniquely-identifying handle used in API URLs — the
    integer `id` is an internal detail. Every AgentRun/AuditRun against this domain
    is a timeline entry (see service.get_property_timeline)."""

    __tablename__ = "properties"
    __table_args__ = (UniqueConstraint("team_id", "company_domain"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    public_id: Mapped[str] = mapped_column(String(36), unique=True, default=_uuid)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id"))
    company_name: Mapped[str] = mapped_column(String(255))
    company_domain: Mapped[str] = mapped_column(String(255))
    created_by_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[dt.datetime] = mapped_column(default=_now)
    # "manual" | "daily" | "weekly" | "monthly" — a stored preference only; there's
    # no scheduler that actually reads this yet (see docs/aeo-audit-framework.md).
    schedule_frequency: Mapped[str] = mapped_column(String(20), default="manual")
    # {category_id: weight}, overriding open_aeo/audit/config/categories/*.json's
    # defaults for this property's scans — see
    # open_aeo.audit.config_loader.apply_category_weight_overrides.
    category_weight_overrides: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    # Fetched once at registration (open_aeo.core.site_metadata.fetch_site_metadata)
    # — best-effort, all nullable since a domain that isn't live yet is still a
    # valid thing to register.
    site_title: Mapped[str | None] = mapped_column(Text, nullable=True)
    site_description: Mapped[str | None] = mapped_column(Text, nullable=True)
    favicon_url: Mapped[str | None] = mapped_column(Text, nullable=True)

    team: Mapped["Team"] = relationship(back_populates="properties")
    shares: Mapped[list["PropertyShare"]] = relationship(back_populates="property")


class PropertyShare(Base):
    """Grants another team read access to a Property, on top of that team's own
    properties (owned via TeamMembership). The one explicit sharing primitive."""

    __tablename__ = "property_shares"
    __table_args__ = (UniqueConstraint("property_id", "shared_with_team_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    property_id: Mapped[int] = mapped_column(ForeignKey("properties.id"))
    shared_with_team_id: Mapped[int] = mapped_column(ForeignKey("teams.id"))
    shared_by_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[dt.datetime] = mapped_column(default=_now)

    property: Mapped["Property"] = relationship(back_populates="shares")


class AgentRun(Base):
    __tablename__ = "agent_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id"))
    property_id: Mapped[int] = mapped_column(ForeignKey("properties.id"))
    trigger: Mapped[str] = mapped_column(String(16))  # 'cli' | 'api'
    status: Mapped[str] = mapped_column(String(16), default="running")  # running|completed|failed
    company_name: Mapped[str] = mapped_column(String(255))
    company_domain: Mapped[str] = mapped_column(String(255))
    competitors: Mapped[list] = mapped_column(JSON, default=list)
    question_count: Mapped[int] = mapped_column(default=0)
    engines: Mapped[list] = mapped_column(JSON, default=list)
    current_stage: Mapped[str | None] = mapped_column(String(64), nullable=True)
    summary: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[dt.datetime] = mapped_column(default=_now)
    completed_at: Mapped[dt.datetime | None] = mapped_column(nullable=True)
    # The Audit Framework run triggered alongside this one (see agent/run.py, which
    # runs it as a synthetic final stage of the same trigger) — nullable because a
    # standalone audit-only run (the low-level POST /api/audits / audit CLI path) has
    # no paired AgentRun.
    audit_run_id: Mapped[int | None] = mapped_column(ForeignKey("audit_runs.id"), nullable=True)
    # Every external URL this run's own stages fetched (technical scan, Reddit
    # search, LLM-grounding cited pages) and what it was for — see
    # open_aeo/evidence_log.py. Does NOT include the linked AuditRun's own fetches,
    # which live on that row instead.
    visited_urls: Mapped[list] = mapped_column(JSON, default=list)
    # Who triggered this scan — set at create_agent_run() time from the resolved
    # identity (open_aeo.core.identity), nullable because older rows predate this
    # column and the CLI path's identity resolution could in principle fail to
    # find a user. See llm_pricing.py / LlmUsage below for what this makes
    # possible: per-user token/cost attribution, not just per-team.
    triggered_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    # The LLM-synthesized executive report (see agent/tools/aeo_analyst.py) —
    # generated once, after the linked AuditRun completes, and persisted here
    # rather than regenerated per report view. Null when generation hasn't run
    # yet (run still in progress) or failed (no API key, bad JSON, API error) —
    # the report template falls back to a plain "analysis unavailable" state
    # rather than fabricating scores, same honesty convention as everywhere else.
    analyst_report: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    # Key of an archived JSON snapshot of analyst_report in object storage (see
    # core/spaces_client.py) — an *additional* copy for the "outlives the row,
    # has a stable object key" case, not the primary read path (the app still
    # reads analyst_report above directly). Null whenever object storage isn't
    # configured or the upload failed; a scan is never blocked on this.
    report_object_key: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # An unguessable token (secrets.token_urlsafe, see service.create_share_token)
    # that makes this one run's report viewable with NO auth at all, via
    # GET /api/public/reports/{token} (api/public.py — the one report route
    # deliberately outside get_current_user). Null by default: a run is never
    # publicly viewable until a member explicitly opts it in. Unique so a
    # token collision can never leak a different run's report.
    share_token: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True, index=True)

    findings: Mapped[list["AuditFinding"]] = relationship(back_populates="run")
    recommendations: Mapped[list["Recommendation"]] = relationship(back_populates="source_run")
    reddit_mentions: Mapped[list["RedditMention"]] = relationship(back_populates="run")
    llm_usage: Mapped[list["LlmUsage"]] = relationship(back_populates="run")


class LlmUsage(Base):
    """One row per LLM API call made while running a scan — see open_aeo/llm_pricing.py
    for the cost-estimation side, and the call sites that record here: citation_check.py
    (the 4 citation-check engines), sentiment_scoring.py, and aeo_analyst.py. Denormalizes
    team_id/user_id from the parent AgentRun (rather than requiring a join for every
    per-user/per-team aggregate query) — set once, from the run, at record time; see
    core/service.py's record_llm_usage.
    """

    __tablename__ = "llm_usage"

    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("agent_runs.id"))
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id"))
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    provider: Mapped[str] = mapped_column(String(32))  # gemini|anthropic|perplexity|openrouter
    model: Mapped[str] = mapped_column(String(64))
    # Which pipeline stage made the call — citation_check|sentiment_scoring|aeo_analyst —
    # not a free-text label, so aggregate-by-purpose queries stay meaningful.
    purpose: Mapped[str] = mapped_column(String(32))
    input_tokens: Mapped[int] = mapped_column(default=0)
    output_tokens: Mapped[int] = mapped_column(default=0)
    # Estimated, not billed — see llm_pricing.py's own docstring on why this is a
    # judgment call, not a verified invoice figure.
    estimated_cost_usd: Mapped[float] = mapped_column(default=0.0)
    created_at: Mapped[dt.datetime] = mapped_column(default=_now)

    run: Mapped["AgentRun"] = relationship(back_populates="llm_usage")


class AuditFinding(Base):
    __tablename__ = "audit_findings"

    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("agent_runs.id"))
    question: Mapped[str] = mapped_column(Text)
    engine: Mapped[str] = mapped_column(String(32))  # gemini|anthropic|perplexity
    brand_mentioned: Mapped[bool] = mapped_column(default=False)
    brand_cited: Mapped[bool] = mapped_column(default=False)
    competitor_mentioned: Mapped[list] = mapped_column(JSON, default=list)
    raw_excerpt: Mapped[str | None] = mapped_column(Text, nullable=True)
    signal_type: Mapped[str] = mapped_column(String(32))  # discoverability|citation_rate|authority
    # Actual URLs the engine cited/grounded on for this question (gemini's Google
    # Search grounding, perplexity's citations) — empty for engines with no browsing
    # (anthropic) even when brand_mentioned is true.
    cited_urls: Mapped[list] = mapped_column(JSON, default=list)
    # Classified only when brand_mentioned is true (see agent/tools/sentiment_scoring.py)
    # — null for findings that never mention the brand, not "neutral" by default.
    sentiment: Mapped[str | None] = mapped_column(String(16), nullable=True)  # positive|neutral|negative
    sentiment_rationale: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(default=_now)

    run: Mapped["AgentRun"] = relationship(back_populates="findings")


class RedditMention(Base):
    __tablename__ = "reddit_mentions"

    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("agent_runs.id"))
    subreddit: Mapped[str] = mapped_column(String(128))
    permalink: Mapped[str] = mapped_column(String(512))
    post_title: Mapped[str] = mapped_column(Text)
    context_quote: Mapped[str] = mapped_column(Text)
    sentiment: Mapped[str] = mapped_column(String(16))  # positive|neutral|negative
    mention_trigger: Mapped[str] = mapped_column(Text)
    competing_alternatives: Mapped[list] = mapped_column(JSON, default=list)
    search_query: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(default=_now)

    run: Mapped["AgentRun"] = relationship(back_populates="reddit_mentions")


class AuditRun(Base):
    """A completed audit-framework run (backend/open_aeo/audit/) — distinct from
    AgentRun, which tracks the ADK-orchestrated AEO agent. Written directly by
    api/audits.py rather than by an agent module, since the audit framework has no
    separate orchestrator process to own this write."""

    __tablename__ = "audit_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id"))
    property_id: Mapped[int] = mapped_column(ForeignKey("properties.id"))
    company_name: Mapped[str] = mapped_column(String(255))
    company_domain: Mapped[str] = mapped_column(String(255))
    competitors: Mapped[list] = mapped_column(JSON, default=list)
    mode: Mapped[str] = mapped_column(String(16))  # quick|fast|standard|deep
    overall_score: Mapped[float] = mapped_column()
    overall_verdict: Mapped[str] = mapped_column(String(32))
    category_scores: Mapped[list] = mapped_column(JSON, default=list)
    # Full per-check detail and the generated recommendations — not just the category
    # summary above. Added for report generation (open_aeo/reporting/): a report for a
    # past run needs the same detail POST /api/audits returns synchronously, not a
    # recomputation (which could legitimately produce a different result against a
    # live site later, defeating the point of a report of what was found then).
    check_results: Mapped[list] = mapped_column(JSON, default=list)
    recommendations: Mapped[list] = mapped_column(JSON, default=list)
    # Every external URL this run's engines fetched and what it was for — see
    # open_aeo/evidence_log.py.
    visited_urls: Mapped[list] = mapped_column(JSON, default=list)
    # The buyer questions llm_grounding_client.py generated and tested, grouped by
    # question with each engine's mentioned/cited/cited_urls result — the standalone
    # Audit Framework path's equivalent of AgentRun's AuditFinding rows, which this
    # run has none of (see open_aeo/audit/runner.py). Shape:
    # [{"question": str, "engines": {engine: {"mentioned":, "cited":, "cited_urls":}}}]
    citation_findings: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[dt.datetime] = mapped_column(default=_now)


class Recommendation(Base):
    __tablename__ = "recommendations"

    id: Mapped[int] = mapped_column(primary_key=True)
    # denormalized from the source run: property_id (not team_id) is what visibility
    # filtering keys off, since a shared property must surface its recommendations
    # too, and property_id alone determines both direct ownership (via Property.team_id)
    # and shared access (via PropertyShare) without storing both FKs redundantly.
    property_id: Mapped[int] = mapped_column(ForeignKey("properties.id"))
    company_domain: Mapped[str] = mapped_column(String(255))  # denormalized from the source run, for filtering
    surface: Mapped[str] = mapped_column(String(32))  # content|technical_seo|structured_data|entity_optimization
    signal_type: Mapped[str] = mapped_column(String(32))  # discoverability|citation_rate|authority
    title: Mapped[str] = mapped_column(String(255))
    description: Mapped[str] = mapped_column(Text)
    rationale: Mapped[str] = mapped_column(Text)
    priority: Mapped[str] = mapped_column(String(16))  # critical|high|medium|low
    estimated_effort: Mapped[str] = mapped_column(String(4), default="M")  # S|M|L
    status: Mapped[str] = mapped_column(String(16), default="pending")  # pending|approved|dismissed
    evidence: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    source_run_id: Mapped[int] = mapped_column(ForeignKey("agent_runs.id"))
    created_at: Mapped[dt.datetime] = mapped_column(default=_now)
    updated_at: Mapped[dt.datetime] = mapped_column(default=_now, onupdate=_now)

    source_run: Mapped["AgentRun"] = relationship(back_populates="recommendations")
    events: Mapped[list["RecommendationEvent"]] = relationship(
        back_populates="recommendation", order_by="RecommendationEvent.created_at"
    )


class RecommendationEvent(Base):
    __tablename__ = "recommendation_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    recommendation_id: Mapped[int] = mapped_column(ForeignKey("recommendations.id"))
    event_type: Mapped[str] = mapped_column(String(32))  # created|status_changed|priority_changed
    actor: Mapped[str] = mapped_column(String(16))  # agent|human
    previous_value: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    new_value: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(default=_now)

    recommendation: Mapped["Recommendation"] = relationship(back_populates="events")


class ResearchRun(Base):
    """Tracks one Grounding Loop pipeline execution (backend/open_aeo/agent/
    research_agent.py) — the Phase 2 analog of AgentRun, kept as its own table
    rather than overloading AgentRun's AEO-specific fields (question_count/engines
    don't apply here). Explicitly triggered, separate from the AEO run."""

    __tablename__ = "research_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id"))
    property_id: Mapped[int] = mapped_column(ForeignKey("properties.id"))
    trigger: Mapped[str] = mapped_column(String(16))  # cli|api
    status: Mapped[str] = mapped_column(String(16), default="running")  # running|completed|failed
    competitors: Mapped[list] = mapped_column(JSON, default=list)
    current_stage: Mapped[str | None] = mapped_column(String(64), nullable=True)
    summary: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[dt.datetime] = mapped_column(default=_now)
    completed_at: Mapped[dt.datetime | None] = mapped_column(nullable=True)
    # Every external URL this run's stages fetched (competitor homepage fetches,
    # comparison-content searches) — see open_aeo/evidence_log.py.
    visited_urls: Mapped[list] = mapped_column(JSON, default=list)


class Icp(Base):
    """One ideal-customer-profile segment for a property, written by
    target_audience_agent. A property may have more than one segment across runs —
    MVP is append-only, no versioning (see docs/plan/architecture-plan.md Phase 3
    for when a real change/version log is needed)."""

    __tablename__ = "icps"

    id: Mapped[int] = mapped_column(primary_key=True)
    property_id: Mapped[int] = mapped_column(ForeignKey("properties.id"))
    segment_name: Mapped[str] = mapped_column(String(255))
    description: Mapped[str] = mapped_column(Text)  # firmographics + problem fit, prose
    pain_points: Mapped[list] = mapped_column(JSON, default=list)
    evidence: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    source_run_id: Mapped[int] = mapped_column(ForeignKey("research_runs.id"))
    created_at: Mapped[dt.datetime] = mapped_column(default=_now)

    personas: Mapped[list["Persona"]] = relationship(back_populates="icp")


class Persona(Base):
    __tablename__ = "personas"

    id: Mapped[int] = mapped_column(primary_key=True)
    icp_id: Mapped[int] = mapped_column(ForeignKey("icps.id"))
    property_id: Mapped[int] = mapped_column(ForeignKey("properties.id"))  # denormalized, for direct filtering
    name: Mapped[str] = mapped_column(String(255))  # e.g. "Growth-stage VP of Marketing"
    role_title: Mapped[str] = mapped_column(String(255))
    goals: Mapped[list] = mapped_column(JSON, default=list)
    pain_points: Mapped[list] = mapped_column(JSON, default=list)
    evidence: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    source_run_id: Mapped[int] = mapped_column(ForeignKey("research_runs.id"))
    created_at: Mapped[dt.datetime] = mapped_column(default=_now)

    icp: Mapped["Icp"] = relationship(back_populates="personas")


class CompetitiveSignal(Base):
    """One real, evidence-backed finding about a named competitor, written by
    competitive_signal_agent. signal_type is one of self_positioning (from the
    competitor's own homepage), comparison_presence (head-to-head content found via
    search), or citation_share (rollup of how often this competitor appears in this
    property's own AuditFinding.competitor_mentioned history)."""

    __tablename__ = "competitive_signals"

    id: Mapped[int] = mapped_column(primary_key=True)
    property_id: Mapped[int] = mapped_column(ForeignKey("properties.id"))
    competitor_name: Mapped[str] = mapped_column(String(255))
    signal_type: Mapped[str] = mapped_column(String(32))
    summary: Mapped[str] = mapped_column(Text)
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    evidence: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    source_run_id: Mapped[int] = mapped_column(ForeignKey("research_runs.id"))
    created_at: Mapped[dt.datetime] = mapped_column(default=_now)


class VoiceOfCustomerSummary(Base):
    """A synthesized rollup over this property's existing RedditMention rows — not a
    new raw-data ingestion table (no credentialed review/support-ticket source
    exists in this project; see the Grounding Loop plan's explicit scope cut). One
    row per research run, not per mention."""

    __tablename__ = "voc_summaries"

    id: Mapped[int] = mapped_column(primary_key=True)
    property_id: Mapped[int] = mapped_column(ForeignKey("properties.id"))
    mention_count: Mapped[int] = mapped_column(default=0)
    sentiment_breakdown: Mapped[dict] = mapped_column(JSON, default=dict)  # {"positive": n, "neutral": n, "negative": n}
    top_alternatives: Mapped[list] = mapped_column(JSON, default=list)  # [{"name": str, "count": int}]
    recurring_themes: Mapped[list] = mapped_column(JSON, default=list)  # short strings, each traceable to >=1 real mention
    source_run_id: Mapped[int] = mapped_column(ForeignKey("research_runs.id"))
    created_at: Mapped[dt.datetime] = mapped_column(default=_now)


class PositioningRun(Base):
    """Tracks one Positioning & Messaging pipeline execution — mirrors
    ResearchRun, kept as its own table for the same reasons (no shared fields
    with AgentRun/ResearchRun worth overloading)."""

    __tablename__ = "positioning_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id"))
    property_id: Mapped[int] = mapped_column(ForeignKey("properties.id"))
    trigger: Mapped[str] = mapped_column(String(16))  # cli|api
    status: Mapped[str] = mapped_column(String(16), default="running")  # running|completed|failed
    current_stage: Mapped[str | None] = mapped_column(String(64), nullable=True)
    summary: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[dt.datetime] = mapped_column(default=_now)
    completed_at: Mapped[dt.datetime | None] = mapped_column(nullable=True)


class Positioning(Base):
    """One generated messaging/differentiation doc for a property. Append-only —
    a new run always creates a new row, never updates one in place (same
    convention as Icp/Persona/CompetitiveSignal), so "was this Positioning
    generated before or after the grounding data it depended on changed" stays a
    stable, answerable question."""

    __tablename__ = "positionings"

    id: Mapped[int] = mapped_column(primary_key=True)
    property_id: Mapped[int] = mapped_column(ForeignKey("properties.id"))
    value_proposition: Mapped[str] = mapped_column(Text)
    differentiation_points: Mapped[list] = mapped_column(JSON, default=list)  # [{"point": str, "evidence": str}]
    messaging_pillars: Mapped[list] = mapped_column(JSON, default=list)  # [{"pillar": str, "description": str, "evidence": str}]
    target_icp_id: Mapped[int | None] = mapped_column(ForeignKey("icps.id"), nullable=True)
    # CoreChangeLog.id high-water mark at generation time — the staleness anchor.
    # Not a live-updated status column: staleness is computed at read time by
    # comparing this against the property's current high-water mark (see
    # service.get_current_positioning), so this value never needs to be kept in
    # sync after the fact.
    generated_at_change_log_id: Mapped[int] = mapped_column()
    source_run_id: Mapped[int] = mapped_column(ForeignKey("positioning_runs.id"))
    created_at: Mapped[dt.datetime] = mapped_column(default=_now)


class CoreChangeLog(Base):
    """General-purpose per-entity change log — the real version of "the Core's
    change/version log" the architecture plan calls for, scoped so far to the
    entities that have a real downstream consumer (Positioning depends on
    Icp/Persona/CompetitiveSignal/VoiceOfCustomerSummary). One row per write;
    append-only, never updated or deleted. Distinct from RecommendationEvent,
    which already serves the recommendation backlog's own human-review history
    (status/priority changes with an actor) — this is for entities that have no
    change tracking at all yet."""

    __tablename__ = "core_change_log"

    id: Mapped[int] = mapped_column(primary_key=True)
    property_id: Mapped[int] = mapped_column(ForeignKey("properties.id"))
    entity_type: Mapped[str] = mapped_column(String(32))  # icp|persona|competitive_signal|voc_summary|positioning
    entity_id: Mapped[int] = mapped_column()
    event_type: Mapped[str] = mapped_column(String(16), default="created")  # only "created" for now — these entities have no update/delete path yet
    created_at: Mapped[dt.datetime] = mapped_column(default=_now)
