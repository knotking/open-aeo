"""The cross-property Home landing dashboard — a team-wide rollup, distinct from
GET /api/properties/{id}/overview which is scoped to one property."""

from fastapi import APIRouter, Depends

from open_aeo.core.home import build_home_overview
from open_aeo.core.identity import get_current_user
from open_aeo.core.models import User
from open_aeo.core.team_schemas import HomeOverviewOut

router = APIRouter(prefix="/api/home", tags=["home"])


@router.get("", response_model=HomeOverviewOut)
def get_home(user: User = Depends(get_current_user)):
    return build_home_overview(user.id)
