"""Team/user/identity routes. GET /api/users and GET /api/identity are dev-only
conveniences that stand in for a login flow (see open_aeo/core/identity.py) — they
exist so the frontend's "acting as" switcher has something to populate without a
real auth system.
"""

from fastapi import APIRouter, Depends, HTTPException

from open_aeo.core import service
from open_aeo.core.identity import get_current_team, get_current_user, resolve_team
from open_aeo.core.models import Team, User
from open_aeo.core.team_schemas import IdentityOut, TeamCreate, TeamMemberAdd, TeamMemberOut, TeamOut, UserOut

router = APIRouter(tags=["teams"])


@router.get("/api/users", response_model=list[UserOut])
def list_users():
    return service.list_users()


@router.get("/api/identity", response_model=IdentityOut)
def get_identity(user: User = Depends(get_current_user)):
    # resolve_team runs first because, for a freshly-bootstrapped user with no
    # memberships yet, it has the side effect of creating their default team — if
    # list_teams_for_user ran first, it would see the pre-bootstrap empty list.
    active_team_id = None
    try:
        active_team_id = resolve_team(None, user).id
    except HTTPException:
        pass
    teams = service.list_teams_for_user(user.id)
    user_out = {
        "id": user.id, "email": user.email, "display_name": user.display_name,
        "created_at": user.created_at, "role": user.role,
    }
    return {"user": user_out, "teams": teams, "active_team_id": active_team_id}


@router.get("/api/teams", response_model=list[TeamOut])
def list_my_teams(user: User = Depends(get_current_user)):
    return service.list_teams_for_user(user.id)


@router.post("/api/teams", response_model=TeamOut)
def create_team(payload: TeamCreate, user: User = Depends(get_current_user)):
    return service.create_team(payload.name, owner_user_id=user.id)


@router.get("/api/teams/{team_id}/members", response_model=list[TeamMemberOut])
def list_members(team_id: int, team: Team = Depends(get_current_team)):
    return service.list_team_members(team_id)


@router.post("/api/teams/{team_id}/members", response_model=TeamMemberOut)
def add_member(team_id: int, payload: TeamMemberAdd, user: User = Depends(get_current_user)):
    try:
        return service.add_team_member(team_id, email=payload.email, role=payload.role, actor_user_id=user.id)
    except ValueError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@router.delete("/api/teams/{team_id}/members/{member_user_id}", status_code=204)
def remove_member(team_id: int, member_user_id: int, user: User = Depends(get_current_user)):
    try:
        service.remove_team_member(team_id, member_user_id, actor_user_id=user.id)
    except ValueError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
