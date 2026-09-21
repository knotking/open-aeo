"""Pydantic request/response models for the audit framework's API surface. Named
`schemas.py` (not `schema`) deliberately — `open_aeo/audit/schema/` is the JSON Schema
directory for category/check/mode definitions; this is unrelated, matching the naming
convention already used in open_aeo/core/schemas.py.
"""

import datetime as dt
from typing import Any

from pydantic import BaseModel


class AuditRequest(BaseModel):
    company_name: str
    company_domain: str
    competitors: list[str] = []
    mode: str = "fast"


class CheckResultOut(BaseModel):
    check_id: str
    raw_value: Any = None
    score: float | None = None
    skipped: bool
    skip_reason: str | None = None
    evidence: Any = None
    confidence: float | None = None


class CategoryScoreOut(BaseModel):
    category_id: str
    category_name: str
    weight: float
    score: float
    verdict: str
    not_assessed: bool
    check_results: list[CheckResultOut]


class RecommendationOut(BaseModel):
    check_id: str
    category_id: str
    title: str
    severity: str
    score: float
    root_cause: str
    business_impact: str
    how_to_fix: str
    estimated_effort: str
    expected_score_gain_check: float
    expected_category_score_gain: float
    expected_ai_visibility_gain: str


class AuditResultOut(BaseModel):
    run_id: int
    company_name: str
    company_domain: str
    mode: str
    overall_score: float
    overall_verdict: str
    categories: list[CategoryScoreOut]
    recommendations: list[RecommendationOut]


class AuditModeOut(BaseModel):
    id: str
    name: str
    target_time_seconds: float | None = None
    max_pages: int | None = None
    js_rendering: bool
    tiers_included: list[str]


class AuditCategoryOut(BaseModel):
    id: str
    name: str
    weight: float
    check_count: int


class AuditRunHistoryOut(BaseModel):
    id: int
    team_id: int
    property_id: int
    company_name: str
    company_domain: str
    mode: str
    overall_score: float
    overall_verdict: str
    created_at: dt.datetime


class CategoryScoreSummaryOut(BaseModel):
    id: str
    name: str
    score: float
    verdict: str
    weight: float


class AuditRunDetailOut(BaseModel):
    """The full persisted detail for one historical run — category_scores is the
    lightweight per-category summary (matches what AuditRunHistoryOut's siblings
    show); check_results and recommendations are flat (not nested under their
    category) since that's how they're stored — see open_aeo.reporting.data for where
    they get regrouped by category for report rendering."""

    id: int
    team_id: int
    property_id: int
    company_name: str
    company_domain: str
    competitors: list[str]
    mode: str
    overall_score: float
    overall_verdict: str
    category_scores: list[CategoryScoreSummaryOut]
    check_results: list[CheckResultOut]
    recommendations: list[RecommendationOut]
    created_at: dt.datetime
