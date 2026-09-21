"""Resolves "current user" and "current team" for a request — two mechanisms,
chosen per-request, not globally:

1. **Real auth** (`X-API-Key` header, see core/auth.py) — always honored when
   present, on any deployment: hashed, looked up against `ApiKey`, 401 if
   missing/revoked. When authenticated this way, `get_current_team` derives
   the team strictly from the user's own membership — a client-supplied
   `X-Open-Aeo-Team-Id` is never trusted once real auth is in play.
2. **Header bootstrap** (`X-Open-Aeo-User-Id`/`X-Open-Aeo-Team-Id`, set by the
   frontend's identity switcher) — client-set and trivially spoofable, data
   segmentation only, not access control. Used when no API key is presented
   *and* `config.REQUIRE_API_KEY` is false (the local-dev default). A real
   deployment sets `OPEN_AEO_REQUIRE_API_KEY=true` so this fallback simply
   can't happen — a keyless request gets 401, not silent bootstrap-user trust.

Every route that touches team-owned data should depend on
get_current_user/get_current_team (or open_aeo.core.service.
list_visible_property_ids, which builds on these) rather than reading
company_domain alone, so that segmentation stays consistent regardless of
which mechanism resolved the request.

resolve_user/resolve_team hold the header-bootstrap logic with plain-Python
defaults, so non-request callers (the CLI path in open_aeo.agent.run) can call
them directly — calling a FastAPI-decorated dependency function directly would
pass the raw Header(default=...) marker object instead of None, since that
marker is only resolved by FastAPI's own request-handling machinery.

Bootstrap, not a hard requirement on scripts/seed.py: an unheadered, keyless
request against a genuinely empty database (with REQUIRE_API_KEY false)
doesn't 404 — resolve_user creates a default local identity (DEFAULT_USER_EMAIL,
role="admin" — see its own note below) and resolve_team gives it a default
team, so the app is fully usable straight out of `docker compose up` with zero
setup. scripts/seed.py exists to populate optional example content, not to
satisfy this path. scripts/create_admin.py exists to bootstrap the *first*
real admin once REQUIRE_API_KEY is actually turned on for a real deployment.

The default user's display name and the default team's name/slug are both literally
"local" — deliberately not a friendlier "Local User" / "My Team" — so a single-user
deployment has one predictable, easy-to-reference identity (e.g. the team slug is
always "local", not a value you'd need to look up first).
"""

from fastapi import Depends, Header, HTTPException
from sqlalchemy import select

from open_aeo.config import REQUIRE_API_KEY
from open_aeo.core.db import new_session
from open_aeo.core.models import ApiKey, Team, TeamMembership, User

DEFAULT_USER_EMAIL = "local@open-aeo.dev"
DEFAULT_USER_NAME = "local"
DEFAULT_TEAM_NAME = "local"


def resolve_user(user_id: int | None) -> User:
    with new_session() as session:
        if user_id is not None:
            user = session.get(User, user_id)
            if user is None:
                raise HTTPException(status_code=404, detail="user not found")
            return user

        # No id given: fall back to the first existing user so an unheadered client
        # (curl, an old test, the CLI) doesn't hard-fail. Dev convenience, not a
        # security boundary — see module docstring.
        user = session.scalars(select(User).order_by(User.id)).first()
        if user is not None:
            return user

    # Nobody has run scripts/seed.py or created an account — bootstrap a default
    # local identity rather than erroring. Delegates to service.create_user_if_missing
    # for its race-safety (unique email + retry-on-conflict): the frontend's identity
    # switcher fires several requests in parallel on first mount, each independently
    # landing here. role="admin": there's exactly one identity in this bootstrap
    # path, so it may as well be able to operate the whole local system (reset,
    # etc.) without friction — the real access-control boundary is
    # REQUIRE_API_KEY, not this role, which only matters once real invited
    # "member" users exist alongside a real admin.
    from open_aeo.core import service

    default_user = service.create_user_if_missing(DEFAULT_USER_EMAIL, DEFAULT_USER_NAME, role="admin")
    with new_session() as session:
        return session.get(User, default_user["id"])


def resolve_team(team_id: int | None, user: User) -> Team:
    with new_session() as session:
        if team_id is not None:
            membership = session.scalars(
                select(TeamMembership).where(
                    TeamMembership.team_id == team_id,
                    TeamMembership.user_id == user.id,
                )
            ).first()
            if membership is None:
                raise HTTPException(status_code=403, detail="not a member of this team")
            return session.get(Team, team_id)

        membership = session.scalars(
            select(TeamMembership).where(TeamMembership.user_id == user.id).order_by(TeamMembership.id)
        ).first()
        if membership is not None:
            return session.get(Team, membership.team_id)

    # This user has no team yet (most often: they were just auto-created above) —
    # give them a default one instead of 400ing. service.create_team already
    # de-duplicates slugs, so a second call for a different user just gets its own
    # "my-team-2" rather than colliding.
    from open_aeo.core import service

    new_team = service.create_team(DEFAULT_TEAM_NAME, owner_user_id=user.id)
    with new_session() as session:
        return session.get(Team, new_team["id"])


def resolve_user_from_api_key(raw_key: str) -> User | None:
    """None means "invalid" (unknown or revoked) — the caller (get_current_user)
    turns that into a 401. Never raises on a bad key; a bad key is expected
    client input, not a server error."""
    from open_aeo.core.auth import hash_api_key

    key_hash = hash_api_key(raw_key)
    with new_session() as session:
        api_key = session.scalars(
            select(ApiKey).where(ApiKey.key_hash == key_hash, ApiKey.revoked_at.is_(None))
        ).first()
        if api_key is None:
            return None
        return session.get(User, api_key.user_id)


def get_current_user(
    x_open_aeo_user_id: int | None = Header(default=None),
    x_api_key: str | None = Header(default=None),
) -> User:
    # A presented key is always honored and always strict, on every
    # deployment — this is what makes REQUIRE_API_KEY=true meaningful rather
    # than just disabling the app for anyone without a key. See module
    # docstring for the full two-mechanism picture.
    if x_api_key is not None:
        user = resolve_user_from_api_key(x_api_key)
        if user is None:
            raise HTTPException(status_code=401, detail="invalid or revoked API key")
        return user
    if REQUIRE_API_KEY:
        raise HTTPException(status_code=401, detail="API key required")
    return resolve_user(x_open_aeo_user_id)


def get_current_team(
    x_open_aeo_team_id: int | None = Header(default=None),
    x_api_key: str | None = Header(default=None),
    user: User = Depends(get_current_user),
) -> Team:
    if x_api_key is not None:
        # Real auth: team comes strictly from this user's own membership — a
        # member belongs to exactly one team — never a client-supplied
        # header, which would let an authenticated member simply claim
        # another team's id.
        return resolve_team(None, user)
    return resolve_team(x_open_aeo_team_id, user)


def require_admin(user: User = Depends(get_current_user)) -> User:
    """System-wide admin only — see User.role's own docstring for how this
    differs from a team-scoped TeamMembership.role. Enforced regardless of
    REQUIRE_API_KEY: the local-dev bootstrap user is role="admin" (see
    resolve_user above), so this never adds local-dev friction, but it does
    mean a real deployment with real invited "member" users gets a real 403,
    not just an unenforced convention."""
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="admin role required")
    return user
