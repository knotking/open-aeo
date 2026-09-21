"""Pydantic response/request models for Positioning & Messaging — same
narrow-scope-per-subsystem convention as research_schemas.py, split off rather
than folded into it since Positioning is a distinct subsystem (it depends on
Grounding Loop data but isn't part of that pipeline).
"""

import datetime as dt

from pydantic import BaseModel


class PositioningRunOut(BaseModel):
    id: int
    team_id: int
    property_id: int
    trigger: str
    status: str
    current_stage: str | None = None
    summary: dict | None = None
    error: str | None = None
    started_at: dt.datetime
    completed_at: dt.datetime | None = None


class PositioningRunCreate(BaseModel):
    """Empty body — unlike ResearchRunCreate's competitors list, everything
    Positioning needs already exists in the Core (ICPs, personas, competitive
    signals, VoC summary)."""


class DifferentiationPointOut(BaseModel):
    point: str
    evidence: str


class MessagingPillarOut(BaseModel):
    pillar: str
    description: str
    evidence: str


class PositioningOut(BaseModel):
    id: int
    property_id: int
    value_proposition: str
    differentiation_points: list[DifferentiationPointOut]
    messaging_pillars: list[MessagingPillarOut]
    target_icp_id: int | None = None
    generated_at_change_log_id: int
    source_run_id: int
    created_at: dt.datetime
    # Computed at read time by comparing generated_at_change_log_id against the
    # property's current CoreChangeLog high-water mark — never persisted, see
    # core/service.py's get_current_positioning.
    is_stale: bool
