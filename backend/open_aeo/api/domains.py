"""The AEO-only API surface — /api/domains + /api/scans.

get_current_user/get_current_team (core/identity.py) now resolve real identity
from an X-API-Key when one's presented, falling back to the spoofable local
header/bootstrap only when REQUIRE_API_KEY is false (see that module's
docstring for the full picture) — member-facing endpoints below didn't need to
change at all for this, since they already depended on those two functions;
only the admin-only endpoints needed an explicit require_admin added.

Deliberately thin, not new logic: domain registration reuses the exact
service.get_or_create_property already proven by /api/properties; scan triggering
reuses the exact agent.run.run_aeo_audit + threading.Thread pattern already proven
by /api/runs. This router exists to give the AEO surface its own path shape
without duplicating what those two already do correctly.

Not built yet: the full
admin console beyond reset/llm-usage/scans-listing, real email delivery for
invites (api/auth_routes.py returns the raw token instead), the queue/worker
split. LLM usage tracking and API-key auth + roles are both now built.
"""

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from open_aeo.core import service
from open_aeo.core.identity import get_current_team, get_current_user, require_admin
from open_aeo.core.models import Team, User
from open_aeo.core.schemas import AgentRunOut
from open_aeo.core.team_schemas import PropertyCreate, PropertyOut

router = APIRouter(tags=["domains"])


@router.post("/api/domains", response_model=PropertyOut, status_code=201)
def register_domain(
    payload: PropertyCreate,
    user: User = Depends(get_current_user),
    team: Team = Depends(get_current_team),
):
    from open_aeo.core.site_metadata import fetch_site_metadata

    prop = service.get_or_create_property(
        team_id=team.id,
        company_name=payload.company_name,
        company_domain=payload.company_domain,
        actor_user_id=user.id,
    )
    metadata = fetch_site_metadata(payload.company_domain)
    service.update_property_metadata(prop["id"], **metadata)
    return service.get_property(prop["public_id"], user.id)


class ScanTrigger(BaseModel):
    competitors: list[str] = []
    question_count: int = 5
    audit_mode: str = "quick"
    webhook_url: str | None = None  # accepted, not dispatched to yet — see module docstring


@router.post("/api/domains/{public_id}/scans", response_model=AgentRunOut, status_code=202)
def trigger_scan(
    public_id: str,
    payload: ScanTrigger,
    user: User = Depends(get_current_user),
    team: Team = Depends(get_current_team),
):
    import threading

    from open_aeo.agent.run import run_aeo_audit

    prop = service.get_property(public_id, user.id)
    if prop is None:
        raise HTTPException(status_code=404, detail="domain not registered")

    run_id = service.create_agent_run(
        trigger="api",
        company_name=prop["company_name"],
        company_domain=prop["company_domain"],
        competitors=payload.competitors,
        question_count=payload.question_count,
        team_id=team.id,
        property_id=prop["id"],
        triggered_by_user_id=user.id,
    )

    def _execute():
        run_aeo_audit(
            company_name=prop["company_name"],
            company_domain=prop["company_domain"],
            competitors=payload.competitors,
            question_count=payload.question_count,
            trigger="api",
            existing_run_id=run_id,
            audit_mode=payload.audit_mode,
        )

    threading.Thread(target=_execute, daemon=True).start()

    return service.get_agent_run(run_id, [prop["id"]])


@router.get("/api/scans/{run_id}", response_model=AgentRunOut)
def get_scan_status(run_id: int, user: User = Depends(get_current_user)):
    property_ids = service.list_visible_property_ids(user.id)
    run = service.get_agent_run(run_id, property_ids)
    if run is None:
        raise HTTPException(status_code=404, detail="scan not found")
    return run


@router.get("/api/scans/{run_id}/report")
def get_scan_report(run_id: int, format: str = "json", level: str = "deep", user: User = Depends(get_current_user)):
    from open_aeo.reporting.data import build_agent_run_report
    from open_aeo.reporting.html import render_agent_run
    from open_aeo.reporting.response import report_response

    property_ids = service.list_visible_property_ids(user.id)
    data = build_agent_run_report(run_id, property_ids)
    return report_response(data, render_agent_run, format, level)


@router.post("/api/scans/{run_id}/share")
def create_scan_share_link(run_id: int, request: Request, user: User = Depends(get_current_user)):
    """Mints a public, unguessable link to this run's report — no X-Api-Key
    needed to view it (GET /api/public/reports/{token}, api/public.py).
    Idempotent: calling this again for the same run returns the same token
    rather than rotating it out from under a link already sent out."""
    property_ids = service.list_visible_property_ids(user.id)
    run = service.get_agent_run(run_id, property_ids)
    if run is None:
        raise HTTPException(status_code=404, detail="scan not found")
    token = service.create_share_token(run_id)
    # request.base_url reports "http" behind a platform load balancer
    # regardless of the real scheme — uvicorn isn't run with --proxy-headers,
    # so it never sees past the TLS-terminating edge. Inferring from host
    # instead of trusting a (spoofable, if trusted blindly) X-Forwarded-Proto
    # header: every real deployment target here is HTTPS-only; only
    # localhost/dev is genuinely plain HTTP.
    host = request.url.netloc
    scheme = "http" if host.startswith("localhost") or host.startswith("127.0.0.1") else "https"
    base = f"{scheme}://{host}"
    return {"token": token, "url": f"{base}/api/public/reports/{token}"}


@router.delete("/api/scans/{run_id}/share", status_code=204)
def revoke_scan_share_link(run_id: int, user: User = Depends(get_current_user)):
    property_ids = service.list_visible_property_ids(user.id)
    run = service.get_agent_run(run_id, property_ids)
    if run is None:
        raise HTTPException(status_code=404, detail="scan not found")
    service.revoke_share_token(run_id)


@router.get("/api/scans/{run_id}/usage")
def get_scan_usage(run_id: int, user: User = Depends(get_current_user)):
    """Every LLM call this scan made, with token counts and estimated cost —
    directly what a single scan's spend looked like, engine by engine and stage
    by stage. See core/models.py's LlmUsage for what "estimated" means."""
    property_ids = service.list_visible_property_ids(user.id)
    run = service.get_agent_run(run_id, property_ids)
    if run is None:
        raise HTTPException(status_code=404, detail="scan not found")
    usage = service.list_llm_usage_for_run(run_id)
    return {
        "run_id": run_id,
        "usage": usage,
        "total_input_tokens": sum(u["input_tokens"] for u in usage),
        "total_output_tokens": sum(u["output_tokens"] for u in usage),
        "total_estimated_cost_usd": round(sum(u["estimated_cost_usd"] for u in usage), 6),
    }


@router.get("/api/admin/llm-usage")
def get_llm_usage(user_id: int | None = None, admin: User = Depends(require_admin), team: Team = Depends(get_current_team)):
    """Aggregated token/cost totals, grouped by purpose — the local stand-in for
    a platform admin-metrics endpoint: ungrouped for platform-wide
    totals, or ?user_id= for one user's own spend across every scan they
    triggered (see AgentRun.triggered_by_user_id). Unfiltered by team beyond the
    caller's own resolved team, same as list_all_scans below — there's only one
    implicit team locally."""
    return service.summarize_llm_usage([team.id], user_id=user_id)


@router.get("/api/admin/scans", response_model=list[AgentRunOut])
def list_all_scans(admin: User = Depends(require_admin)):
    """The local stand-in for a platform-wide GET /api/admin/scans —
    unfiltered here since there's only one implicit team/user locally; the
    eventual ?user_id=/?team_id= filters need real multi-tenancy to mean
    anything."""
    property_ids = service.list_visible_property_ids(admin.id)
    return service.list_agent_runs(property_ids)


@router.post("/api/admin/reset", status_code=200)
def reset_local_data(admin: User = Depends(require_admin)):
    """The local stand-in for a platform-wide POST /api/admin/reset —
    always scope "all" here, since there's only one implicit team locally.
    Genuinely destructive: every domain and scan, gone. No audit_log entry
    written (that table doesn't exist in this local pass) — see module
    docstring for what's deferred. Previously had NO auth dependency at all —
    admin-only is a real fix, not a formality, now that REQUIRE_API_KEY exists
    to actually enforce it on a real deployment."""
    from open_aeo.core.db import init_db, reset_db

    reset_db()
    init_db()
    return {"reset": True}
