"""Routes for the config-driven audit framework (open_aeo/audit/) — a deterministic
checklist engine (12 categories, 80 checks) that complements the ADK-orchestrated AEO
agent's LLM reasoning (/api/runs). As of the AEO-agent-triggers-this-too change, this
router is the **low-level, standalone** way to run just the checklist (scripting, CI,
a fast/no-LLM check) — the primary, top-level user-facing trigger is now
`POST /api/runs`, which runs the exact same logic (open_aeo.audit.runner) as a
synthetic final stage rather than presenting it as a separate action.

Runs synchronously within the request — Quick/Fast modes finish in well under the
request lifetime, but Standard/Deep modes make several sequential LLM-grounding calls
and can take a minute or more. There's no background-thread + polling here (unlike
/api/runs).
"""

from fastapi import APIRouter, Depends, HTTPException

from open_aeo.audit.schemas import (
    AuditCategoryOut,
    AuditModeOut,
    AuditRequest,
    AuditResultOut,
    AuditRunDetailOut,
    AuditRunHistoryOut,
)
from open_aeo.core.identity import get_current_team, get_current_user
from open_aeo.core.models import Team, User

router = APIRouter(prefix="/api/audits", tags=["audits"])


# All literal sub-paths (/history, /modes, /categories) are registered before the
# dynamic /{run_id} below — an int-path route registered earlier would otherwise
# swallow these requests first, fail to parse "history"/"modes"/etc. as an int, and
# 422 instead of matching the literal route (the same trap already flagged in
# api/recommendations.py).
@router.get("/history", response_model=list[AuditRunHistoryOut])
def list_audit_run_history(limit: int = 50, user: User = Depends(get_current_user)):
    from open_aeo.core import service

    property_ids = service.list_visible_property_ids(user.id)
    return service.list_audit_runs(property_ids, limit=limit)


@router.get("/modes", response_model=list[AuditModeOut])
def list_modes():
    from open_aeo.audit.config_loader import load_audit_config

    cfg = load_audit_config()
    return list(cfg.modes.values())


@router.get("/categories", response_model=list[AuditCategoryOut])
def list_categories():
    from open_aeo.audit.config_loader import load_audit_config

    cfg = load_audit_config()
    return [
        {"id": c["id"], "name": c["name"], "weight": c["weight"], "check_count": len(c["checks"])}
        for c in cfg.categories
    ]


@router.get("/{run_id}", response_model=AuditRunDetailOut)
def get_audit_run(run_id: int, user: User = Depends(get_current_user)):
    from open_aeo.core import service

    property_ids = service.list_visible_property_ids(user.id)
    run = service.get_audit_run(run_id, property_ids)
    if run is None:
        raise HTTPException(status_code=404, detail="audit run not found")
    return run


@router.get("/{run_id}/report")
def get_audit_run_report(
    run_id: int, format: str = "html", level: str = "deep", user: User = Depends(get_current_user)
):
    from open_aeo.core import service
    from open_aeo.reporting.data import build_audit_run_report
    from open_aeo.reporting.html import render_audit_run
    from open_aeo.reporting.response import report_response

    property_ids = service.list_visible_property_ids(user.id)
    data = build_audit_run_report(run_id, property_ids)
    return report_response(data, render_audit_run, format, level)


@router.post("", response_model=AuditResultOut)
def run_audit(
    payload: AuditRequest,
    user: User = Depends(get_current_user),
    team: Team = Depends(get_current_team),
):
    """The low-level, standalone way to run just the checklist — useful for
    scripting/CI or a fast/no-LLM check. The primary, top-level user-facing path is
    now POST /api/runs, which runs this same logic (via open_aeo.audit.runner) as a
    synthetic final stage of the AEO agent pipeline rather than a separate action.
    """
    from open_aeo.audit.config_loader import load_audit_config
    from open_aeo.audit.runner import run_audit_framework
    from open_aeo.core import service

    cfg = load_audit_config()
    if payload.mode not in cfg.modes:
        raise HTTPException(status_code=400, detail=f"unknown mode {payload.mode!r}; known: {sorted(cfg.modes)}")

    prop = service.get_or_create_property(
        team_id=team.id,
        company_name=payload.company_name,
        company_domain=payload.company_domain,
        actor_user_id=user.id,
    )

    return run_audit_framework(
        payload.company_name, payload.company_domain, payload.competitors, payload.mode, team.id, prop["id"]
    )
