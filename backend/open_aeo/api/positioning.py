import threading

from fastapi import APIRouter, Depends, HTTPException

from open_aeo.core import service
from open_aeo.core.identity import get_current_user
from open_aeo.core.models import User
from open_aeo.core.positioning_schemas import PositioningOut, PositioningRunCreate, PositioningRunOut

router = APIRouter(prefix="/api/properties/{public_id}/positioning", tags=["positioning"])


def _require_property(public_id: str, user: User) -> dict:
    prop = service.get_property(public_id, user.id)
    if prop is None:
        raise HTTPException(status_code=404, detail="property not found")
    return prop


@router.post("", response_model=PositioningRunOut, status_code=202)
def trigger_positioning_run(public_id: str, payload: PositioningRunCreate, user: User = Depends(get_current_user)):
    prop = _require_property(public_id, user)

    # A real 400, not a 202 that quietly produces nothing — Positioning has
    # nothing honest to synthesize from without Grounding Loop data first (see
    # positioning_writer_agent's own instruction-level backstop for the same
    # check, defensive in depth but this is the check that actually matters).
    if not service.list_icps_for_property(prop["id"]):
        raise HTTPException(
            status_code=400,
            detail="no Grounding Loop data yet for this property — run research from the Audience tab first",
        )

    # Deferred import: the agent module depends on google-adk and shouldn't be a
    # hard import-time dependency for the rest of the API — same reasoning as the
    # deferred import in api/research.py.
    from open_aeo.agent.positioning_run import run_positioning_pipeline

    run_id = service.create_positioning_run(trigger="api", team_id=prop["team_id"], property_id=prop["id"])

    def _execute():
        run_positioning_pipeline(property_id=prop["id"], trigger="api", existing_run_id=run_id)

    threading.Thread(target=_execute, daemon=True).start()

    return service.get_positioning_run(run_id, [prop["id"]])


@router.get("/runs", response_model=list[PositioningRunOut])
def list_runs(public_id: str, user: User = Depends(get_current_user)):
    prop = _require_property(public_id, user)
    return service.list_positioning_runs([prop["id"]])


@router.get("/runs/{positioning_run_id}", response_model=PositioningRunOut)
def get_run(public_id: str, positioning_run_id: int, user: User = Depends(get_current_user)):
    prop = _require_property(public_id, user)
    run = service.get_positioning_run(positioning_run_id, [prop["id"]])
    if run is None:
        raise HTTPException(status_code=404, detail="positioning run not found")
    return run


@router.get("", response_model=PositioningOut | None)
def get_current(public_id: str, user: User = Depends(get_current_user)):
    prop = _require_property(public_id, user)
    return service.get_current_positioning(prop["id"])


@router.get("/history", response_model=list[PositioningOut])
def get_history(public_id: str, user: User = Depends(get_current_user)):
    prop = _require_property(public_id, user)
    return service.list_positioning_history(prop["id"])
