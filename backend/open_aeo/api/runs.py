import threading

from fastapi import APIRouter, Depends, HTTPException

from open_aeo.core import service
from open_aeo.core.identity import get_current_team, get_current_user
from open_aeo.core.models import Team, User
from open_aeo.core.schemas import AgentRunCreate, AgentRunDetailOut, AgentRunOut

router = APIRouter(prefix="/api/runs", tags=["runs"])


@router.get("", response_model=list[AgentRunOut])
def list_runs(user: User = Depends(get_current_user)):
    property_ids = service.list_visible_property_ids(user.id)
    return service.list_agent_runs(property_ids)


@router.get("/{run_id}", response_model=AgentRunDetailOut)
def get_run(run_id: int, user: User = Depends(get_current_user)):
    property_ids = service.list_visible_property_ids(user.id)
    run = service.get_agent_run(run_id, property_ids)
    if run is None:
        raise HTTPException(status_code=404, detail="run not found")
    if run.get("audit_run"):
        from open_aeo.reporting.data import audit_run_dict_to_result

        run["audit_run"] = audit_run_dict_to_result(run["audit_run"])
    return run


@router.get("/{run_id}/report")
def get_run_report(
    run_id: int, format: str = "html", level: str = "deep", user: User = Depends(get_current_user)
):
    from open_aeo.reporting.data import build_agent_run_report
    from open_aeo.reporting.html import render_agent_run
    from open_aeo.reporting.response import report_response

    property_ids = service.list_visible_property_ids(user.id)
    data = build_agent_run_report(run_id, property_ids)
    return report_response(data, render_agent_run, format, level)


@router.post("", response_model=AgentRunOut, status_code=202)
def create_run(
    payload: AgentRunCreate,
    user: User = Depends(get_current_user),
    team: Team = Depends(get_current_team),
):
    # Deferred import: the agent module depends on google-adk and shouldn't be a hard
    # import-time dependency for the rest of the API (e.g. running tests/seed against
    # just the Core + recommendations endpoints).
    from open_aeo.agent.run import run_aeo_audit

    prop = service.get_or_create_property(
        team_id=team.id,
        company_name=payload.company_name,
        company_domain=payload.company_domain,
        actor_user_id=user.id,
    )

    run_id = service.create_agent_run(
        trigger="api",
        company_name=payload.company_name,
        company_domain=payload.company_domain,
        competitors=payload.competitors,
        question_count=payload.question_count,
        team_id=team.id,
        property_id=prop["id"],
        triggered_by_user_id=user.id,
    )

    def _execute():
        run_aeo_audit(
            company_name=payload.company_name,
            company_domain=payload.company_domain,
            competitors=payload.competitors,
            question_count=payload.question_count,
            trigger="api",
            existing_run_id=run_id,
            audit_mode=payload.audit_mode,
        )

    threading.Thread(target=_execute, daemon=True).start()

    run = service.get_agent_run(run_id, [prop["id"]])
    return run
