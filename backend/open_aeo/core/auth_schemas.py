"""Pydantic request/response models for the invite/accept/login flow — see
core/auth.py for the underlying crypto and api/auth_routes.py for the
endpoints these back."""

import datetime as dt

from pydantic import BaseModel

from open_aeo.core.team_schemas import UserOut


class InviteCreate(BaseModel):
    email: str
    role: str = "member"  # team-scoped role granted on accept — see Invite.role's docstring


class InviteOut(BaseModel):
    id: int
    team_id: int
    email: str
    role: str
    created_at: dt.datetime
    accepted_at: dt.datetime | None = None
    revoked_at: dt.datetime | None = None


class InviteCreated(BaseModel):
    invite: InviteOut
    # Raw, shown exactly once — no email delivery yet, so
    # this is how an admin actually gets the link to send someone right now.
    token: str


class InviteAccept(BaseModel):
    display_name: str
    password: str


class ApiKeyIssued(BaseModel):
    user: UserOut
    api_key: str


class LoginRequest(BaseModel):
    email: str
    password: str


class LoginResponse(BaseModel):
    api_key: str
