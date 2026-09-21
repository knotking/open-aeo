"""Invite/accept/login endpoints — the public, token-authenticated surface.

No email delivery yet: POST .../invites returns the raw
invite token directly in its response rather than emailing it — a local
stand-in an admin can copy/paste for now, same "return instead of dispatch"
pattern as every other not-yet-built integration this session.

POST /api/auth/login issues a *fresh* API key rather than literally "the same"
one the original design described — see service.authenticate_user's own
docstring for why that's a deliberate, named divergence, not an oversight.
"""

from fastapi import APIRouter, Depends, HTTPException

from open_aeo.core import service
from open_aeo.core.auth_schemas import (
    ApiKeyIssued,
    InviteAccept,
    InviteCreate,
    InviteCreated,
    LoginRequest,
    LoginResponse,
)
from open_aeo.core.identity import require_admin
from open_aeo.core.models import User

router = APIRouter(tags=["auth"])


@router.post("/api/admin/teams/{team_id}/invites", response_model=InviteCreated, status_code=201)
def create_invite(team_id: int, payload: InviteCreate, admin: User = Depends(require_admin)):
    try:
        invite, raw_token = service.create_invite(team_id, payload.email, payload.role)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"invite": invite, "token": raw_token}


@router.post("/api/invites/{token}/accept", response_model=ApiKeyIssued, status_code=201)
def accept_invite(token: str, payload: InviteAccept):
    result = service.accept_invite(token, payload.display_name, payload.password)
    if result is None:
        raise HTTPException(status_code=400, detail="invalid, already-accepted, or revoked invite token")
    return result


@router.post("/api/auth/login", response_model=LoginResponse)
def login(payload: LoginRequest):
    api_key = service.authenticate_user(payload.email, payload.password)
    if api_key is None:
        # Deliberately identical error for "no such email" and "wrong password"
        # — distinguishing them would let a failed attempt enumerate valid
        # emails, same reasoning as service.authenticate_user's own docstring.
        raise HTTPException(status_code=401, detail="invalid email or password")
    return {"api_key": api_key}
