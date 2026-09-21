from fastapi import APIRouter, Depends, HTTPException, Request

from open_aeo.core import service
from open_aeo.core.identity import get_current_team, get_current_user
from open_aeo.core.models import Team, User
from open_aeo.core.team_schemas import (
    PropertyCreate,
    PropertyDetailOut,
    PropertyOut,
    PropertyOverviewOut,
    PropertySettingsUpdate,
    PropertyShareCreate,
    PropertyTimelineEntryOut,
)

router = APIRouter(prefix="/api/properties", tags=["properties"])


@router.get("", response_model=list[PropertyOut])
def list_properties(user: User = Depends(get_current_user)):
    return service.list_properties_for_user(user.id)


@router.post("", response_model=PropertyDetailOut, status_code=201)
def register_property(
    payload: PropertyCreate,
    user: User = Depends(get_current_user),
    team: Team = Depends(get_current_team),
):
    """Registration only — no scan triggered. Distinct from the implicit
    get_or_create_property side effect POST /api/runs and POST /api/audits
    already do; this is the real, standalone "just register a domain" route."""
    from open_aeo.core.site_metadata import fetch_site_metadata

    prop = service.get_or_create_property(
        team_id=team.id,
        company_name=payload.company_name,
        company_domain=payload.company_domain,
        actor_user_id=user.id,
    )
    metadata = fetch_site_metadata(payload.company_domain)
    service.update_property_metadata(prop["id"], **metadata)

    updated = service.get_property(prop["public_id"], user.id)
    return updated


@router.get("/{public_id}", response_model=PropertyDetailOut)
def get_property(public_id: str, user: User = Depends(get_current_user)):
    prop = service.get_property(public_id, user.id)
    if prop is None:
        raise HTTPException(status_code=404, detail="property not found")
    return prop


@router.get("/{public_id}/timeline", response_model=list[PropertyTimelineEntryOut])
def get_timeline(public_id: str, user: User = Depends(get_current_user)):
    if service.get_property(public_id, user.id) is None:
        raise HTTPException(status_code=404, detail="property not found")
    return service.get_property_timeline(public_id)


@router.get("/{public_id}/overview", response_model=PropertyOverviewOut)
def get_overview(public_id: str, user: User = Depends(get_current_user)):
    from open_aeo.core.overview import build_property_overview

    data = build_property_overview(public_id, user.id)
    if data is None:
        raise HTTPException(status_code=404, detail="property not found")
    return data


@router.patch("/{public_id}/settings", response_model=PropertyDetailOut)
def update_settings(public_id: str, payload: PropertySettingsUpdate, user: User = Depends(get_current_user)):
    if payload.category_weight_overrides is not None:
        from open_aeo.audit.config_loader import load_audit_config

        known_ids = {c["id"] for c in load_audit_config().categories}
        unknown = set(payload.category_weight_overrides) - known_ids
        if unknown:
            raise HTTPException(status_code=400, detail=f"unknown category id(s): {sorted(unknown)}")

    prop = service.update_property_settings(
        public_id,
        user.id,
        schedule_frequency=payload.schedule_frequency,
        category_weight_overrides=payload.category_weight_overrides,
    )
    if prop is None:
        raise HTTPException(status_code=404, detail="property not found")
    return prop


@router.get("/{public_id}/report")
def get_property_report(
    request: Request,
    public_id: str,
    format: str = "html",
    level: str = "deep",
    user: User = Depends(get_current_user),
):
    from open_aeo.reporting.data import build_property_report
    from open_aeo.reporting.html import render_property
    from open_aeo.reporting.response import report_response

    data = build_property_report(public_id, user.id)
    # The rendered HTML is opened as a blob: URL in the browser (see
    # api/client.ts::openReport), whose origin is the *frontend's*, not this
    # backend's — a root-relative href like "/api/runs/..." inside that document
    # would resolve against the frontend origin and 404. Threading the actual
    # request origin through makes the "Full reports" cross-links absolute and
    # correct regardless of what host/port this backend is reached on.
    base_url = str(request.base_url).rstrip("/")
    return report_response(data, render_property, format, level, base_url)


@router.post("/{public_id}/shares", status_code=201)
def share(public_id: str, payload: PropertyShareCreate, user: User = Depends(get_current_user)):
    try:
        return service.share_property(public_id, target_team_id=payload.team_id, actor_user_id=user.id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/{public_id}/shares/{team_id}", status_code=204)
def unshare(public_id: str, team_id: int, user: User = Depends(get_current_user)):
    try:
        service.unshare_property(public_id, target_team_id=team_id, actor_user_id=user.id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
