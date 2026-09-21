"""Pydantic response/request models for the Grounding Loop (Research & Intelligence
+ Target Audience) — kept separate from core/schemas.py and core/team_schemas.py,
following team_schemas.py's own precedent of splitting off by scope rather than
letting one schema file grow unbounded.
"""

import datetime as dt

from pydantic import BaseModel


class ResearchRunOut(BaseModel):
    id: int
    team_id: int
    property_id: int
    trigger: str
    status: str
    competitors: list[str]
    current_stage: str | None = None
    summary: dict | None = None
    error: str | None = None
    started_at: dt.datetime
    completed_at: dt.datetime | None = None


class ResearchRunCreate(BaseModel):
    competitors: list[str] = []


class PersonaOut(BaseModel):
    id: int
    icp_id: int
    property_id: int
    name: str
    role_title: str
    goals: list[str]
    pain_points: list[str]
    evidence: dict | None = None
    source_run_id: int
    created_at: dt.datetime


class IcpOut(BaseModel):
    id: int
    property_id: int
    segment_name: str
    description: str
    pain_points: list[str]
    evidence: dict | None = None
    source_run_id: int
    created_at: dt.datetime


class IcpDetailOut(IcpOut):
    personas: list[PersonaOut] = []


class CompetitiveSignalOut(BaseModel):
    id: int
    property_id: int
    competitor_name: str
    signal_type: str  # self_positioning | comparison_presence | citation_share
    summary: str
    source_url: str | None = None
    evidence: dict | None = None
    source_run_id: int
    created_at: dt.datetime


class VocAlternativeOut(BaseModel):
    name: str
    count: int


class VocSummaryOut(BaseModel):
    id: int
    property_id: int
    mention_count: int
    sentiment_breakdown: dict[str, int]
    top_alternatives: list[VocAlternativeOut]
    recurring_themes: list[str]
    source_run_id: int
    created_at: dt.datetime
