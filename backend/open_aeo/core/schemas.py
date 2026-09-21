import datetime as dt

from pydantic import BaseModel

from open_aeo.audit.schemas import AuditResultOut


class RecommendationOut(BaseModel):
    id: int
    property_id: int
    company_domain: str
    surface: str
    signal_type: str
    title: str
    description: str
    rationale: str
    priority: str
    estimated_effort: str
    status: str
    evidence: dict | None = None
    source_run_id: int
    created_at: dt.datetime
    updated_at: dt.datetime


class RecommendationEventOut(BaseModel):
    id: int
    recommendation_id: int
    event_type: str
    actor: str
    previous_value: dict | None = None
    new_value: dict | None = None
    created_at: dt.datetime


class RecommendationPatch(BaseModel):
    status: str | None = None
    priority: str | None = None


class AgentRunOut(BaseModel):
    id: int
    team_id: int
    property_id: int
    trigger: str
    status: str
    company_name: str
    company_domain: str
    competitors: list[str]
    question_count: int
    engines: list[str]
    current_stage: str | None = None
    summary: dict | None = None
    error: str | None = None
    started_at: dt.datetime
    completed_at: dt.datetime | None = None
    # The Audit Framework run triggered as this run's synthetic final stage (see
    # open_aeo/agent/run.py) — always set for a completed run; null only while the
    # run is still in progress, or it failed before reaching that stage.
    audit_run_id: int | None = None
    # Who triggered this scan — see core/models.py's AgentRun.triggered_by_user_id
    # and llm_pricing.py; null for runs created before this column existed.
    triggered_by_user_id: int | None = None
    # Object-storage key for an archived analyst-report snapshot, if the
    # upload happened — see core/spaces_client.py. Null whenever storage isn't
    # configured or the upload failed; never load-bearing for reading the
    # report itself (see analyst_report on the report response instead).
    report_object_key: str | None = None


class RedditMentionOut(BaseModel):
    id: int
    run_id: int
    subreddit: str
    permalink: str
    post_title: str
    context_quote: str
    sentiment: str
    mention_trigger: str
    competing_alternatives: list[str]
    search_query: str | None = None
    created_at: dt.datetime


class AgentRunDetailOut(AgentRunOut):
    findings: list[dict] = []
    recommendations: list[RecommendationOut] = []
    reddit_mentions: list[RedditMentionOut] = []
    # Nested category->checks shape (AuditResultOut, the same shape POST /api/audits
    # already returns), not the flat storage shape — built by
    # open_aeo.reporting.data.audit_run_dict_to_result in the api/runs.py handler, so
    # the frontend can reuse its existing AuditCategoryCard/AuditRecommendationCard
    # components unchanged.
    audit_run: AuditResultOut | None = None


class AgentRunCreate(BaseModel):
    company_name: str
    company_domain: str
    competitors: list[str] = []
    question_count: int = 5
    audit_mode: str = "quick"
