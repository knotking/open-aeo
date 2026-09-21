from fastapi import APIRouter, Depends, HTTPException

from open_aeo.core import service
from open_aeo.core.identity import get_current_user
from open_aeo.core.models import User
from open_aeo.core.schemas import RecommendationEventOut, RecommendationOut, RecommendationPatch

router = APIRouter(prefix="/api/recommendations", tags=["recommendations"])


@router.get("", response_model=list[RecommendationOut])
def list_recommendations(
    surface: str | None = None,
    signal_type: str | None = None,
    status: str | None = None,
    priority: str | None = None,
    estimated_effort: str | None = None,
    domain: str | None = None,
    user: User = Depends(get_current_user),
):
    property_ids = service.list_visible_property_ids(user.id)
    return service.list_recommendations(
        property_ids,
        surface=surface,
        signal_type=signal_type,
        status=status,
        priority=priority,
        estimated_effort=estimated_effort,
        domain=domain,
    )


# Registered before /{recommendation_id}: that route is int-typed, so "domains" would
# otherwise 422 trying to parse as an id instead of falling through to this route.
@router.get("/domains", response_model=list[str])
def list_domains(user: User = Depends(get_current_user)):
    property_ids = service.list_visible_property_ids(user.id)
    return service.list_recommendation_domains(property_ids)


@router.get("/{recommendation_id}", response_model=RecommendationOut)
def get_recommendation(recommendation_id: int, user: User = Depends(get_current_user)):
    property_ids = service.list_visible_property_ids(user.id)
    rec = service.get_recommendation(recommendation_id, property_ids)
    if rec is None:
        raise HTTPException(status_code=404, detail="recommendation not found")
    return rec


@router.get("/{recommendation_id}/events", response_model=list[RecommendationEventOut])
def get_recommendation_events(recommendation_id: int, user: User = Depends(get_current_user)):
    property_ids = service.list_visible_property_ids(user.id)
    if service.get_recommendation(recommendation_id, property_ids) is None:
        raise HTTPException(status_code=404, detail="recommendation not found")
    return service.list_recommendation_events(recommendation_id)


@router.patch("/{recommendation_id}", response_model=RecommendationOut)
def patch_recommendation(recommendation_id: int, patch: RecommendationPatch, user: User = Depends(get_current_user)):
    if patch.status is None and patch.priority is None:
        raise HTTPException(status_code=400, detail="must set status and/or priority")
    property_ids = service.list_visible_property_ids(user.id)
    if service.get_recommendation(recommendation_id, property_ids) is None:
        raise HTTPException(status_code=404, detail="recommendation not found")
    try:
        result = None
        if patch.status is not None:
            result = service.update_recommendation_status(recommendation_id, patch.status)
        if patch.priority is not None:
            result = service.update_recommendation_priority(recommendation_id, patch.priority)
        return result
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
