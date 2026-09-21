import threading

from fastapi import APIRouter, Depends, HTTPException

from open_aeo.core import service
from open_aeo.core.identity import get_current_user
from open_aeo.core.models import User
from open_aeo.core.research_schemas import (
    CompetitiveSignalOut,
    IcpDetailOut,
    ResearchRunCreate,
    ResearchRunOut,
    VocSummaryOut,
)

router = APIRouter(prefix="/api/properties/{public_id}/research", tags=["research"])


def _require_property(public_id: str, user: User) -> dict:
    prop = service.get_property(public_id, user.id)
    if prop is None:
        raise HTTPException(status_code=404, detail="property not found")
    return prop


@router.post("", response_model=ResearchRunOut, status_code=202)
def trigger_research_run(public_id: str, payload: ResearchRunCreate, user: User = Depends(get_current_user)):
    prop = _require_property(public_id, user)

    # Deferred import: the agent module depends on google-adk and shouldn't be a
    # hard import-time dependency for the rest of the API — same reasoning as the
    # deferred import in api/runs.py.
    from open_aeo.agent.research_run import run_research_pipeline

    run_id = service.create_research_run(
        trigger="api", competitors=payload.competitors, team_id=prop["team_id"], property_id=prop["id"]
    )

    def _execute():
        run_research_pipeline(
            company_name=prop["company_name"],
            company_domain=prop["company_domain"],
            competitors=payload.competitors,
            trigger="api",
            existing_run_id=run_id,
        )

    threading.Thread(target=_execute, daemon=True).start()

    return service.get_research_run(run_id, [prop["id"]])


@router.get("/runs", response_model=list[ResearchRunOut])
def list_runs(public_id: str, user: User = Depends(get_current_user)):
    prop = _require_property(public_id, user)
    return service.list_research_runs([prop["id"]])


@router.get("/runs/{research_run_id}", response_model=ResearchRunOut)
def get_run(public_id: str, research_run_id: int, user: User = Depends(get_current_user)):
    prop = _require_property(public_id, user)
    run = service.get_research_run(research_run_id, [prop["id"]])
    if run is None:
        raise HTTPException(status_code=404, detail="research run not found")
    return run


@router.get("/audience", response_model=list[IcpDetailOut])
def get_audience(public_id: str, user: User = Depends(get_current_user)):
    prop = _require_property(public_id, user)
    return service.list_icps_for_property(prop["id"])


@router.get("/competitive-signals", response_model=list[CompetitiveSignalOut])
def get_competitive_signals(public_id: str, user: User = Depends(get_current_user)):
    prop = _require_property(public_id, user)
    return service.list_competitive_signals_for_property(prop["id"])


@router.get("/voice-of-customer", response_model=VocSummaryOut | None)
def get_voice_of_customer(public_id: str, user: User = Depends(get_current_user)):
    prop = _require_property(public_id, user)
    return service.get_latest_voc_summary(prop["id"])
