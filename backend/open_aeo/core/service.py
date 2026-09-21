"""The Core's actual read/write contract.

Ownership boundary (enforced by convention, not runtime auth — this is the MVP's
concrete stand-in for the architecture doc's "no two writers of the same entity" rule):

- Agent-only writes: create_agent_run, complete_agent_run, update_run_stage,
  record_audit_finding, create_recommendation, record_reddit_mention,
  create_research_run, complete_research_run, update_research_run_stage,
  create_icp, create_persona, create_competitive_signal, create_voc_summary,
  create_positioning_run, complete_positioning_run, update_positioning_run_stage,
  create_positioning. Only open_aeo.agent.* should call these.
- UI-only writes (narrow): update_recommendation_status, update_recommendation_priority.
  Only open_aeo.api.* should call these — and only these two fields are ever settable
  from the UI side.
- record_audit_run is the one write owned directly by open_aeo.api.audits (the audit
  framework has no separate agent module to own it) — a single write of a completed
  result, never updated afterward, so it doesn't need the running/completed/failed
  lifecycle AgentRun has.
- Shared reads: everything else.

Tenancy: every AgentRun/AuditRun/Recommendation belongs to exactly one Property (the
analyzed domain), which belongs to exactly one owning Team. Visibility for a user is
the union of properties their team(s) own and properties explicitly shared with their
team(s) via PropertyShare — see list_visible_property_ids, which every list_* read
below filters through. This is real data segmentation, but identity itself
(open_aeo.core.identity) is header-based, not password-authenticated — see that
module's docstring.
"""

import datetime as dt

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from open_aeo.core.db import new_session
from open_aeo.core.models import (
    AgentRun,
    ApiKey,
    AuditFinding,
    AuditRun,
    CompetitiveSignal,
    CoreChangeLog,
    Icp,
    Invite,
    LlmUsage,
    Persona,
    Positioning,
    PositioningRun,
    Property,
    PropertyShare,
    Recommendation,
    RecommendationEvent,
    RedditMention,
    ResearchRun,
    Team,
    TeamMembership,
    User,
    VoiceOfCustomerSummary,
)


def _now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _append_change_log(session, property_id: int, entity_type: str, entity_id: int) -> None:
    """Appends one CoreChangeLog row in the caller's own transaction (call after
    session.flush() has assigned entity_id, before session.commit()) — so the
    change-log write can never succeed while the entity write it's logging fails,
    or vice versa. See CoreChangeLog's docstring for what this is for."""
    session.add(CoreChangeLog(property_id=property_id, entity_type=entity_type, entity_id=entity_id))


def _run_to_dict(run: AgentRun) -> dict:
    return {
        "id": run.id,
        "team_id": run.team_id,
        "property_id": run.property_id,
        "trigger": run.trigger,
        "status": run.status,
        "company_name": run.company_name,
        "company_domain": run.company_domain,
        "competitors": run.competitors,
        "question_count": run.question_count,
        "engines": run.engines,
        "current_stage": run.current_stage,
        "summary": run.summary,
        "error": run.error,
        "started_at": run.started_at,
        "completed_at": run.completed_at,
        "audit_run_id": run.audit_run_id,
        "visited_urls": run.visited_urls,
        "analyst_report": run.analyst_report,
        "triggered_by_user_id": run.triggered_by_user_id,
        "report_object_key": run.report_object_key,
    }


def _audit_run_to_dict(run: AuditRun) -> dict:
    return {
        "id": run.id,
        "team_id": run.team_id,
        "property_id": run.property_id,
        "company_name": run.company_name,
        "company_domain": run.company_domain,
        "competitors": run.competitors,
        "mode": run.mode,
        "overall_score": run.overall_score,
        "overall_verdict": run.overall_verdict,
        "category_scores": run.category_scores,
        "check_results": run.check_results,
        "recommendations": run.recommendations,
        "visited_urls": run.visited_urls,
        "citation_findings": run.citation_findings,
        "created_at": run.created_at,
    }


def _recommendation_to_dict(rec: Recommendation) -> dict:
    return {
        "id": rec.id,
        "property_id": rec.property_id,
        "company_domain": rec.company_domain,
        "surface": rec.surface,
        "signal_type": rec.signal_type,
        "title": rec.title,
        "description": rec.description,
        "rationale": rec.rationale,
        "priority": rec.priority,
        "estimated_effort": rec.estimated_effort,
        "status": rec.status,
        "evidence": rec.evidence,
        "source_run_id": rec.source_run_id,
        "created_at": rec.created_at,
        "updated_at": rec.updated_at,
    }


def _event_to_dict(event: RecommendationEvent) -> dict:
    return {
        "id": event.id,
        "recommendation_id": event.recommendation_id,
        "event_type": event.event_type,
        "actor": event.actor,
        "previous_value": event.previous_value,
        "new_value": event.new_value,
        "created_at": event.created_at,
    }


def _finding_to_dict(finding: AuditFinding) -> dict:
    return {
        "id": finding.id,
        "run_id": finding.run_id,
        "question": finding.question,
        "engine": finding.engine,
        "brand_mentioned": finding.brand_mentioned,
        "brand_cited": finding.brand_cited,
        "competitor_mentioned": finding.competitor_mentioned,
        "raw_excerpt": finding.raw_excerpt,
        "signal_type": finding.signal_type,
        "cited_urls": finding.cited_urls,
        "sentiment": finding.sentiment,
        "sentiment_rationale": finding.sentiment_rationale,
        "created_at": finding.created_at,
    }


def _reddit_mention_to_dict(mention: RedditMention) -> dict:
    return {
        "id": mention.id,
        "run_id": mention.run_id,
        "subreddit": mention.subreddit,
        "permalink": mention.permalink,
        "post_title": mention.post_title,
        "context_quote": mention.context_quote,
        "sentiment": mention.sentiment,
        "mention_trigger": mention.mention_trigger,
        "competing_alternatives": mention.competing_alternatives,
        "search_query": mention.search_query,
        "created_at": mention.created_at,
    }


def _research_run_to_dict(run: ResearchRun) -> dict:
    return {
        "id": run.id,
        "team_id": run.team_id,
        "property_id": run.property_id,
        "trigger": run.trigger,
        "status": run.status,
        "competitors": run.competitors,
        "current_stage": run.current_stage,
        "summary": run.summary,
        "error": run.error,
        "started_at": run.started_at,
        "completed_at": run.completed_at,
        "visited_urls": run.visited_urls,
    }


def _icp_to_dict(icp: Icp) -> dict:
    return {
        "id": icp.id,
        "property_id": icp.property_id,
        "segment_name": icp.segment_name,
        "description": icp.description,
        "pain_points": icp.pain_points,
        "evidence": icp.evidence,
        "source_run_id": icp.source_run_id,
        "created_at": icp.created_at,
    }


def _persona_to_dict(persona: Persona) -> dict:
    return {
        "id": persona.id,
        "icp_id": persona.icp_id,
        "property_id": persona.property_id,
        "name": persona.name,
        "role_title": persona.role_title,
        "goals": persona.goals,
        "pain_points": persona.pain_points,
        "evidence": persona.evidence,
        "source_run_id": persona.source_run_id,
        "created_at": persona.created_at,
    }


def _competitive_signal_to_dict(signal: CompetitiveSignal) -> dict:
    return {
        "id": signal.id,
        "property_id": signal.property_id,
        "competitor_name": signal.competitor_name,
        "signal_type": signal.signal_type,
        "summary": signal.summary,
        "source_url": signal.source_url,
        "evidence": signal.evidence,
        "source_run_id": signal.source_run_id,
        "created_at": signal.created_at,
    }


def _voc_summary_to_dict(summary: VoiceOfCustomerSummary) -> dict:
    return {
        "id": summary.id,
        "property_id": summary.property_id,
        "mention_count": summary.mention_count,
        "sentiment_breakdown": summary.sentiment_breakdown,
        "top_alternatives": summary.top_alternatives,
        "recurring_themes": summary.recurring_themes,
        "source_run_id": summary.source_run_id,
        "created_at": summary.created_at,
    }


def _positioning_run_to_dict(run: PositioningRun) -> dict:
    return {
        "id": run.id,
        "team_id": run.team_id,
        "property_id": run.property_id,
        "trigger": run.trigger,
        "status": run.status,
        "current_stage": run.current_stage,
        "summary": run.summary,
        "error": run.error,
        "started_at": run.started_at,
        "completed_at": run.completed_at,
    }


def _positioning_to_dict(positioning: Positioning) -> dict:
    # is_stale is deliberately not computed here — this is a pure ORM->dict
    # converter, no session queries. Callers (get_current_positioning,
    # list_positioning_history) add it after comparing against the property's
    # current change-log high-water mark. See CoreChangeLog's docstring.
    return {
        "id": positioning.id,
        "property_id": positioning.property_id,
        "value_proposition": positioning.value_proposition,
        "differentiation_points": positioning.differentiation_points,
        "messaging_pillars": positioning.messaging_pillars,
        "target_icp_id": positioning.target_icp_id,
        "generated_at_change_log_id": positioning.generated_at_change_log_id,
        "source_run_id": positioning.source_run_id,
        "created_at": positioning.created_at,
    }


def _user_to_dict(user: User) -> dict:
    return {
        "id": user.id,
        "email": user.email,
        "display_name": user.display_name,
        "created_at": user.created_at,
        # System-wide admin/member — see User.role's own docstring. Never
        # includes password_hash: that's deliberately absent from every dict
        # this module hands back, so it can never leak through an API response
        # regardless of which endpoint reads a user.
        "role": user.role,
    }


def _team_to_dict(team: Team) -> dict:
    return {
        "id": team.id,
        "name": team.name,
        "slug": team.slug,
        "created_at": team.created_at,
    }


def _member_to_dict(membership: TeamMembership, user: User) -> dict:
    return {
        "user_id": user.id,
        "email": user.email,
        "display_name": user.display_name,
        "role": membership.role,
        "joined_at": membership.created_at,
    }


def _property_to_dict(prop: Property, access: str) -> dict:
    return {
        "id": prop.id,  # internal FK target — not exposed by the PropertyOut schema, public_id is the external handle
        "public_id": prop.public_id,
        "team_id": prop.team_id,
        "company_name": prop.company_name,
        "company_domain": prop.company_domain,
        "created_by_user_id": prop.created_by_user_id,
        "created_at": prop.created_at,
        "access": access,  # "owned" | "shared" — which side of PropertyShare granted visibility
        "schedule_frequency": prop.schedule_frequency,
        "category_weight_overrides": prop.category_weight_overrides,
        "site_title": prop.site_title,
        "site_description": prop.site_description,
        "favicon_url": prop.favicon_url,
    }


# --- Teams, users, membership -------------------------------------------------


def _slugify(name: str) -> str:
    base = "-".join(name.strip().lower().split())
    return base or "team"


def list_users() -> list[dict]:
    """Dev-only: every seeded user, for the frontend's identity switcher — this
    stands in for a login/user-directory endpoint (see open_aeo.core.identity)."""
    with new_session() as session:
        return [_user_to_dict(u) for u in session.scalars(select(User).order_by(User.id)).all()]


def create_user_if_missing(email: str, display_name: str, role: str = "member") -> dict:
    """Race-safe: two callers can both pass the "does this email exist" check before
    either commits (e.g. open_aeo.core.identity's default-identity bootstrap, hit by
    several requests the frontend fires in parallel on first mount). The unique
    constraint on User.email is the real guard — on conflict, roll back and read
    back whichever row won, rather than erroring. `role` only applies when this
    call is the one that actually creates the user — a pre-existing user's role
    is never overwritten by a later create_user_if_missing call for the same email.
    """
    email = email.strip().lower()
    with new_session() as session:
        user = session.scalars(select(User).where(User.email == email)).first()
        if user is None:
            user = User(email=email, display_name=display_name, role=role)
            session.add(user)
            try:
                session.commit()
            except IntegrityError:
                session.rollback()
                user = session.scalars(select(User).where(User.email == email)).first()
            else:
                session.refresh(user)
        return _user_to_dict(user)


def _invite_to_dict(invite: Invite) -> dict:
    return {
        "id": invite.id,
        "team_id": invite.team_id,
        "email": invite.email,
        "role": invite.role,
        "created_at": invite.created_at,
        "accepted_at": invite.accepted_at,
        "revoked_at": invite.revoked_at,
    }


def create_api_key_for_user(user_id: int) -> str:
    """Issues a new API key for a user, returning the raw value — shown once,
    never retrievable again (see ApiKey.key_hash / core/auth.py)."""
    from open_aeo.core.auth import generate_api_key

    with new_session() as session:
        if session.get(User, user_id) is None:
            raise ValueError(f"user {user_id} not found")
        raw_key, key_hash = generate_api_key()
        session.add(ApiKey(user_id=user_id, key_hash=key_hash))
        session.commit()
        return raw_key


def revoke_api_keys_for_user(user_id: int) -> None:
    """Revokes every currently-active key for a user — used by authenticate_
    user's "issue a fresh key on login" flow (see its own docstring) and
    available for an explicit key-revocation admin action."""
    with new_session() as session:
        keys = session.scalars(select(ApiKey).where(ApiKey.user_id == user_id, ApiKey.revoked_at.is_(None))).all()
        for key in keys:
            key.revoked_at = _now()
        session.commit()


def create_invite(team_id: int, email: str, role: str = "member") -> tuple[dict, str]:
    """Returns (invite_dict, raw_token) — the raw token is handed back once in
    the admin API response (no email delivery yet; still pending) and never
    persisted, only its hash."""
    from open_aeo.core.auth import generate_invite_token

    with new_session() as session:
        if session.get(Team, team_id) is None:
            raise ValueError(f"team {team_id} not found")
        raw_token, token_hash = generate_invite_token()
        invite = Invite(team_id=team_id, email=email.strip().lower(), token_hash=token_hash, role=role)
        session.add(invite)
        session.commit()
        session.refresh(invite)
        return _invite_to_dict(invite), raw_token


def get_invite_by_token(raw_token: str) -> dict | None:
    from open_aeo.core.auth import hash_invite_token

    token_hash = hash_invite_token(raw_token)
    with new_session() as session:
        invite = session.scalars(select(Invite).where(Invite.token_hash == token_hash)).first()
        return _invite_to_dict(invite) if invite else None


def accept_invite(raw_token: str, display_name: str, password: str) -> dict | None:
    """Validates the token (exists, not already accepted, not revoked), creates
    the User (role always "member" — see User.role's docstring; an invite can
    never grant platform-admin) plus their TeamMembership and a fresh API key,
    and marks the invite accepted. Returns None for any invalid-token case
    rather than raising — "bad token" is expected client input, not a server
    error."""
    from open_aeo.core.auth import generate_api_key, hash_invite_token, hash_password

    token_hash = hash_invite_token(raw_token)
    with new_session() as session:
        invite = session.scalars(select(Invite).where(Invite.token_hash == token_hash)).first()
        if invite is None or invite.accepted_at is not None or invite.revoked_at is not None:
            return None

        user = session.scalars(select(User).where(User.email == invite.email)).first()
        if user is None:
            user = User(email=invite.email, display_name=display_name, role="member")
            session.add(user)
            session.flush()
        user.password_hash = hash_password(password)

        existing_membership = session.scalars(
            select(TeamMembership).where(
                TeamMembership.team_id == invite.team_id, TeamMembership.user_id == user.id
            )
        ).first()
        if existing_membership is None:
            session.add(TeamMembership(team_id=invite.team_id, user_id=user.id, role=invite.role))

        raw_key, key_hash = generate_api_key()
        session.add(ApiKey(user_id=user.id, key_hash=key_hash))

        invite.accepted_at = _now()
        session.commit()
        session.refresh(user)

        return {"user": _user_to_dict(user), "api_key": raw_key}


def authenticate_user(email: str, password: str) -> str | None:
    """Verifies email+password and, on success, issues and returns a FRESH API
    key (revoking any prior active ones for this user) — a deliberate, named
    divergence from the original "login returns that same API key" design:
    returning the literal original key isn't possible once only its hash is
    stored (ApiKey.key_hash's own docstring), and reversibly storing keys just
    to satisfy that exact phrasing isn't worth the security tradeoff. Returns
    None on any failure (unknown email, no password set, wrong password) —
    never distinguishes which, so a failed attempt can't be used to enumerate
    valid emails."""
    from open_aeo.core.auth import verify_password

    email = email.strip().lower()
    with new_session() as session:
        user = session.scalars(select(User).where(User.email == email)).first()
        if user is None or not user.password_hash or not verify_password(password, user.password_hash):
            return None
        user_id = user.id

    revoke_api_keys_for_user(user_id)
    return create_api_key_for_user(user_id)


def create_team(name: str, owner_user_id: int) -> dict:
    with new_session() as session:
        if session.get(User, owner_user_id) is None:
            raise ValueError(f"user {owner_user_id} not found")

        slug = _slugify(name)
        suffix = 1
        candidate = slug
        while session.scalars(select(Team).where(Team.slug == candidate)).first() is not None:
            suffix += 1
            candidate = f"{slug}-{suffix}"

        team = Team(name=name, slug=candidate)
        session.add(team)
        session.flush()
        session.add(TeamMembership(team_id=team.id, user_id=owner_user_id, role="owner"))
        session.commit()
        session.refresh(team)
        return _team_to_dict(team)


def list_teams_for_user(user_id: int) -> list[dict]:
    with new_session() as session:
        stmt = (
            select(Team)
            .join(TeamMembership, TeamMembership.team_id == Team.id)
            .where(TeamMembership.user_id == user_id)
            .order_by(Team.id)
        )
        return [_team_to_dict(t) for t in session.scalars(stmt).all()]


def list_team_members(team_id: int) -> list[dict]:
    with new_session() as session:
        stmt = (
            select(TeamMembership, User)
            .join(User, User.id == TeamMembership.user_id)
            .where(TeamMembership.team_id == team_id)
            .order_by(TeamMembership.created_at)
        )
        return [_member_to_dict(m, u) for m, u in session.execute(stmt).all()]


def _require_team_role(session, team_id: int, user_id: int, allowed_roles: set[str]) -> TeamMembership:
    membership = session.scalars(
        select(TeamMembership).where(TeamMembership.team_id == team_id, TeamMembership.user_id == user_id)
    ).first()
    if membership is None:
        raise ValueError("not a member of this team")
    if membership.role not in allowed_roles:
        raise ValueError(f"role '{membership.role}' cannot perform this action (needs {sorted(allowed_roles)})")
    return membership


def add_team_member(team_id: int, email: str, role: str, actor_user_id: int) -> dict:
    if role not in {"owner", "admin", "member"}:
        raise ValueError(f"invalid role: {role}")
    with new_session() as session:
        _require_team_role(session, team_id, actor_user_id, {"owner", "admin"})

        email = email.strip().lower()
        user = session.scalars(select(User).where(User.email == email)).first()
        if user is None:
            user = User(email=email, display_name=email.split("@")[0])
            session.add(user)
            session.flush()

        existing = session.scalars(
            select(TeamMembership).where(TeamMembership.team_id == team_id, TeamMembership.user_id == user.id)
        ).first()
        if existing is not None:
            existing.role = role
            membership = existing
        else:
            membership = TeamMembership(team_id=team_id, user_id=user.id, role=role)
            session.add(membership)
        session.commit()
        session.refresh(membership)
        return _member_to_dict(membership, user)


def remove_team_member(team_id: int, user_id: int, actor_user_id: int) -> None:
    with new_session() as session:
        _require_team_role(session, team_id, actor_user_id, {"owner", "admin"})
        membership = session.scalars(
            select(TeamMembership).where(TeamMembership.team_id == team_id, TeamMembership.user_id == user_id)
        ).first()
        if membership is None:
            raise ValueError("membership not found")
        session.delete(membership)
        session.commit()


# --- Properties (the analyzed-domain entity) + sharing -------------------------


def get_or_create_property(team_id: int, company_name: str, company_domain: str, actor_user_id: int) -> dict:
    company_domain = company_domain.strip().lower()
    with new_session() as session:
        existing = session.scalars(
            select(Property).where(Property.team_id == team_id, Property.company_domain == company_domain)
        ).first()
        if existing is not None:
            return _property_to_dict(existing, access="owned")

        prop = Property(
            team_id=team_id,
            company_name=company_name,
            company_domain=company_domain,
            created_by_user_id=actor_user_id,
        )
        session.add(prop)
        session.commit()
        session.refresh(prop)
        return _property_to_dict(prop, access="owned")


def list_visible_property_ids(user_id: int) -> list[int]:
    """Property ids owned by any team the user belongs to, plus properties shared
    with any of those teams. This is what every list_* read below filters through."""
    with new_session() as session:
        team_ids = list(session.scalars(select(TeamMembership.team_id).where(TeamMembership.user_id == user_id)))
        if not team_ids:
            return []
        owned = select(Property.id).where(Property.team_id.in_(team_ids))
        shared = select(PropertyShare.property_id).where(PropertyShare.shared_with_team_id.in_(team_ids))
        return list(set(session.scalars(owned).all()) | set(session.scalars(shared).all()))


def list_properties_for_user(user_id: int) -> list[dict]:
    with new_session() as session:
        team_ids = list(session.scalars(select(TeamMembership.team_id).where(TeamMembership.user_id == user_id)))
        if not team_ids:
            return []

        owned = session.scalars(select(Property).where(Property.team_id.in_(team_ids))).all()
        shared_ids = set(
            session.scalars(select(PropertyShare.property_id).where(PropertyShare.shared_with_team_id.in_(team_ids)))
        )
        owned_ids = {p.id for p in owned}
        shared = (
            session.scalars(select(Property).where(Property.id.in_(shared_ids - owned_ids))).all()
            if shared_ids - owned_ids
            else []
        )

        result = [_property_to_dict(p, access="owned") for p in owned]
        result += [_property_to_dict(p, access="shared") for p in shared]
        result.sort(key=lambda p: p["created_at"], reverse=True)
        return result


def get_property(public_id: str, user_id: int) -> dict | None:
    with new_session() as session:
        prop = session.scalars(select(Property).where(Property.public_id == public_id)).first()
        if prop is None:
            return None
        visible_ids = set(list_visible_property_ids(user_id))
        if prop.id not in visible_ids:
            return None
        team_ids = list(session.scalars(select(TeamMembership.team_id).where(TeamMembership.user_id == user_id)))
        access = "owned" if prop.team_id in team_ids else "shared"
        data = _property_to_dict(prop, access=access)
        data["shares"] = [
            {"team_id": s.shared_with_team_id, "shared_at": s.created_at}
            for s in session.scalars(select(PropertyShare).where(PropertyShare.property_id == prop.id)).all()
        ]
        return data


def get_property_by_id(property_id: int) -> dict | None:
    """No visibility check — for trusted internal callers (the agent pipeline
    reading its own property's settings), same pattern as get_agent_run's
    property_ids=None. Not exposed by any route."""
    with new_session() as session:
        prop = session.get(Property, property_id)
        if prop is None:
            return None
        return _property_to_dict(prop, access="owned")


def update_property_metadata(
    property_id: int,
    site_title: str | None,
    site_description: str | None,
    favicon_url: str | None,
) -> None:
    """Internal write, not visibility-checked — called right after
    get_or_create_property in the same registration request, same trust level."""
    with new_session() as session:
        prop = session.get(Property, property_id)
        if prop is None:
            raise ValueError(f"property {property_id} not found")
        prop.site_title = site_title
        prop.site_description = site_description
        prop.favicon_url = favicon_url
        session.commit()


def update_property_settings(
    public_id: str,
    user_id: int,
    schedule_frequency: str | None = None,
    category_weight_overrides: dict[str, float] | None = None,
) -> dict | None:
    """Category id validation against the real audit config happens at the API
    boundary (open_aeo/api/properties.py) — this just persists whatever it's given."""
    with new_session() as session:
        prop = session.scalars(select(Property).where(Property.public_id == public_id)).first()
        if prop is None:
            return None
        visible_ids = set(list_visible_property_ids(user_id))
        if prop.id not in visible_ids:
            return None

        if schedule_frequency is not None:
            prop.schedule_frequency = schedule_frequency
        if category_weight_overrides is not None:
            prop.category_weight_overrides = category_weight_overrides
        session.commit()
        session.refresh(prop)

        team_ids = list(session.scalars(select(TeamMembership.team_id).where(TeamMembership.user_id == user_id)))
        access = "owned" if prop.team_id in team_ids else "shared"
        data = _property_to_dict(prop, access=access)
        data["shares"] = [
            {"team_id": s.shared_with_team_id, "shared_at": s.created_at}
            for s in session.scalars(select(PropertyShare).where(PropertyShare.property_id == prop.id)).all()
        ]
        return data


def get_property_timeline(public_id: str) -> list[dict] | None:
    with new_session() as session:
        prop = session.scalars(select(Property).where(Property.public_id == public_id)).first()
        if prop is None:
            return None

        agent_runs = session.scalars(select(AgentRun).where(AgentRun.property_id == prop.id)).all()
        linked_audit_run_ids = {run.audit_run_id for run in agent_runs if run.audit_run_id is not None}

        entries = []
        for run in agent_runs:
            entry = {
                "kind": "aeo_run",
                "id": run.id,
                "status": run.status,
                "summary": run.summary,
                "timestamp": run.started_at,
                "audit_run_id": run.audit_run_id,
            }
            if run.audit_run_id is not None:
                linked = session.get(AuditRun, run.audit_run_id)
                if linked is not None:
                    entry["audit_overall_score"] = linked.overall_score
                    entry["audit_overall_verdict"] = linked.overall_verdict
            entries.append(entry)
        # A standalone AuditRun (triggered via the low-level POST /api/audits or the
        # audit CLI, not as part of an AEO run) still gets its own entry — one already
        # linked from an AgentRun above doesn't, so a single triggered "run" produces
        # one timeline row, not two.
        for run in session.scalars(select(AuditRun).where(AuditRun.property_id == prop.id)).all():
            if run.id in linked_audit_run_ids:
                continue
            entries.append(
                {
                    "kind": "audit_run",
                    "id": run.id,
                    "mode": run.mode,
                    "overall_score": run.overall_score,
                    "overall_verdict": run.overall_verdict,
                    "timestamp": run.created_at,
                }
            )
        entries.sort(key=lambda e: e["timestamp"], reverse=True)
        return entries


def share_property(public_id: str, target_team_id: int, actor_user_id: int) -> dict:
    with new_session() as session:
        prop = session.scalars(select(Property).where(Property.public_id == public_id)).first()
        if prop is None:
            raise ValueError(f"property {public_id} not found")
        _require_team_role(session, prop.team_id, actor_user_id, {"owner", "admin"})
        if session.get(Team, target_team_id) is None:
            raise ValueError(f"team {target_team_id} not found")
        if target_team_id == prop.team_id:
            raise ValueError("cannot share a property with its own owning team")

        existing = session.scalars(
            select(PropertyShare).where(
                PropertyShare.property_id == prop.id, PropertyShare.shared_with_team_id == target_team_id
            )
        ).first()
        if existing is not None:
            return {"property_id": prop.public_id, "shared_with_team_id": target_team_id, "shared_at": existing.created_at}

        share = PropertyShare(property_id=prop.id, shared_with_team_id=target_team_id, shared_by_user_id=actor_user_id)
        session.add(share)
        session.commit()
        session.refresh(share)
        return {"property_id": prop.public_id, "shared_with_team_id": target_team_id, "shared_at": share.created_at}


def unshare_property(public_id: str, target_team_id: int, actor_user_id: int) -> None:
    with new_session() as session:
        prop = session.scalars(select(Property).where(Property.public_id == public_id)).first()
        if prop is None:
            raise ValueError(f"property {public_id} not found")
        _require_team_role(session, prop.team_id, actor_user_id, {"owner", "admin"})

        share = session.scalars(
            select(PropertyShare).where(
                PropertyShare.property_id == prop.id, PropertyShare.shared_with_team_id == target_team_id
            )
        ).first()
        if share is None:
            raise ValueError("share not found")
        session.delete(share)
        session.commit()


# --- Agent-only writes -----------------------------------------------------


def create_agent_run(
    trigger: str,
    company_name: str,
    company_domain: str,
    competitors: list[str],
    question_count: int,
    team_id: int,
    property_id: int,
    triggered_by_user_id: int | None = None,
) -> int:
    with new_session() as session:
        run = AgentRun(
            team_id=team_id,
            property_id=property_id,
            trigger=trigger,
            status="running",
            company_name=company_name,
            company_domain=company_domain,
            competitors=competitors,
            question_count=question_count,
            engines=[],
            triggered_by_user_id=triggered_by_user_id,
        )
        session.add(run)
        session.commit()
        session.refresh(run)
        return run.id


def complete_agent_run(
    run_id: int,
    status: str,
    summary: dict | None = None,
    error: str | None = None,
    engines: list[str] | None = None,
    visited_urls: list[dict] | None = None,
) -> None:
    with new_session() as session:
        run = session.get(AgentRun, run_id)
        if run is None:
            raise ValueError(f"agent_run {run_id} not found")
        run.status = status
        run.summary = summary
        run.error = error
        if engines is not None:
            run.engines = engines
        if visited_urls is not None:
            run.visited_urls = visited_urls
        run.completed_at = _now()
        session.commit()


def update_run_stage(run_id: int, stage: str) -> None:
    """Records which pipeline sub-agent is currently active, for progress display.

    Not part of the change/version log — this is transient operational status, not a
    Core entity write, so it doesn't get a recommendation_events-style audit trail.
    """
    with new_session() as session:
        run = session.get(AgentRun, run_id)
        if run is None:
            raise ValueError(f"agent_run {run_id} not found")
        run.current_stage = stage
        session.commit()


def create_research_run(
    trigger: str,
    competitors: list[str],
    team_id: int,
    property_id: int,
) -> int:
    with new_session() as session:
        run = ResearchRun(
            team_id=team_id,
            property_id=property_id,
            trigger=trigger,
            status="running",
            competitors=competitors,
        )
        session.add(run)
        session.commit()
        session.refresh(run)
        return run.id


def complete_research_run(
    run_id: int,
    status: str,
    summary: dict | None = None,
    error: str | None = None,
    visited_urls: list[dict] | None = None,
) -> None:
    with new_session() as session:
        run = session.get(ResearchRun, run_id)
        if run is None:
            raise ValueError(f"research_run {run_id} not found")
        run.status = status
        run.summary = summary
        run.error = error
        if visited_urls is not None:
            run.visited_urls = visited_urls
        run.completed_at = _now()
        session.commit()


def update_research_run_stage(run_id: int, stage: str) -> None:
    with new_session() as session:
        run = session.get(ResearchRun, run_id)
        if run is None:
            raise ValueError(f"research_run {run_id} not found")
        run.current_stage = stage
        session.commit()


def record_audit_finding(
    run_id: int,
    question: str,
    engine: str,
    brand_mentioned: bool,
    brand_cited: bool,
    competitor_mentioned: list[str],
    raw_excerpt: str | None,
    signal_type: str,
    cited_urls: list[str] | None = None,
    sentiment: str | None = None,
    sentiment_rationale: str | None = None,
) -> int:
    with new_session() as session:
        finding = AuditFinding(
            run_id=run_id,
            question=question,
            engine=engine,
            brand_mentioned=brand_mentioned,
            brand_cited=brand_cited,
            competitor_mentioned=competitor_mentioned,
            raw_excerpt=raw_excerpt,
            signal_type=signal_type,
            cited_urls=cited_urls or [],
            sentiment=sentiment,
            sentiment_rationale=sentiment_rationale,
        )
        session.add(finding)
        session.commit()
        session.refresh(finding)
        return finding.id


def summarize_signal_findings(run_id: int, signal_type: str) -> dict:
    """A same-run, deterministic sample count of how many buyer questions this
    signal_type's gap actually shows up in — computed here (not left to the LLM
    recommendation-writer stage) so it can't be guessed or skipped. "Gap" is the
    absence this signal_type measures: not cited for citation_rate, not mentioned
    for discoverability/authority. Not a market-size or revenue estimate — just
    what this run's own findings show."""
    with new_session() as session:
        findings = session.scalars(
            select(AuditFinding).where(AuditFinding.run_id == run_id, AuditFinding.signal_type == signal_type)
        ).all()

        questions = {f.question for f in findings}
        if signal_type == "citation_rate":
            gap_questions = {f.question for f in findings if not f.brand_cited}
        else:
            gap_questions = {f.question for f in findings if not f.brand_mentioned}

        return {
            "gap_count": len(gap_questions),
            "total_count": len(questions),
            "example_questions": sorted(gap_questions)[:3],
        }


def create_recommendation(
    run_id: int,
    company_domain: str,
    surface: str,
    signal_type: str,
    title: str,
    description: str,
    rationale: str,
    priority: str,
    estimated_effort: str = "M",
    evidence: dict | None = None,
) -> int:
    with new_session() as session:
        run = session.get(AgentRun, run_id)
        if run is None:
            raise ValueError(f"agent_run {run_id} not found")
        rec = Recommendation(
            property_id=run.property_id,
            company_domain=company_domain,
            surface=surface,
            signal_type=signal_type,
            title=title,
            description=description,
            rationale=rationale,
            priority=priority,
            estimated_effort=estimated_effort,
            status="pending",
            evidence=evidence,
            source_run_id=run_id,
        )
        session.add(rec)
        session.flush()

        event = RecommendationEvent(
            recommendation_id=rec.id,
            event_type="created",
            actor="agent",
            previous_value=None,
            new_value={"surface": surface, "priority": priority, "status": "pending"},
        )
        session.add(event)
        session.commit()
        session.refresh(rec)
        return rec.id


def record_reddit_mention(
    run_id: int,
    subreddit: str,
    permalink: str,
    post_title: str,
    context_quote: str,
    sentiment: str,
    mention_trigger: str,
    competing_alternatives: list[str],
    search_query: str | None = None,
) -> int:
    if sentiment not in {"positive", "neutral", "negative"}:
        raise ValueError(f"invalid sentiment: {sentiment}")
    with new_session() as session:
        mention = RedditMention(
            run_id=run_id,
            subreddit=subreddit,
            permalink=permalink,
            post_title=post_title,
            context_quote=context_quote,
            sentiment=sentiment,
            mention_trigger=mention_trigger,
            competing_alternatives=competing_alternatives,
            search_query=search_query,
        )
        session.add(mention)
        session.commit()
        session.refresh(mention)
        return mention.id


def create_icp(
    source_run_id: int,
    segment_name: str,
    description: str,
    pain_points: list[str],
    evidence: dict | None = None,
) -> int:
    """property_id is resolved from source_run_id's ResearchRun, same pattern as
    create_recommendation resolving property_id from an AgentRun — the tool layer
    never has to pass property_id itself."""
    with new_session() as session:
        run = session.get(ResearchRun, source_run_id)
        if run is None:
            raise ValueError(f"research_run {source_run_id} not found")
        icp = Icp(
            property_id=run.property_id,
            segment_name=segment_name,
            description=description,
            pain_points=pain_points,
            evidence=evidence,
            source_run_id=source_run_id,
        )
        session.add(icp)
        session.flush()
        _append_change_log(session, run.property_id, "icp", icp.id)
        session.commit()
        session.refresh(icp)
        return icp.id


def create_persona(
    icp_id: int,
    name: str,
    role_title: str,
    goals: list[str],
    pain_points: list[str],
    source_run_id: int,
    evidence: dict | None = None,
) -> int:
    """property_id is resolved from the parent Icp, not passed separately."""
    with new_session() as session:
        icp = session.get(Icp, icp_id)
        if icp is None:
            raise ValueError(f"icp {icp_id} not found")
        persona = Persona(
            icp_id=icp_id,
            property_id=icp.property_id,
            name=name,
            role_title=role_title,
            goals=goals,
            pain_points=pain_points,
            evidence=evidence,
            source_run_id=source_run_id,
        )
        session.add(persona)
        session.flush()
        _append_change_log(session, icp.property_id, "persona", persona.id)
        session.commit()
        session.refresh(persona)
        return persona.id


def create_competitive_signal(
    source_run_id: int,
    competitor_name: str,
    signal_type: str,
    summary: str,
    source_url: str | None = None,
    evidence: dict | None = None,
) -> int:
    if signal_type not in {"self_positioning", "comparison_presence", "citation_share"}:
        raise ValueError(f"invalid signal_type: {signal_type}")
    with new_session() as session:
        run = session.get(ResearchRun, source_run_id)
        if run is None:
            raise ValueError(f"research_run {source_run_id} not found")
        signal = CompetitiveSignal(
            property_id=run.property_id,
            competitor_name=competitor_name,
            signal_type=signal_type,
            summary=summary,
            source_url=source_url,
            evidence=evidence,
            source_run_id=source_run_id,
        )
        session.add(signal)
        session.flush()
        _append_change_log(session, run.property_id, "competitive_signal", signal.id)
        session.commit()
        session.refresh(signal)
        return signal.id


def create_voc_summary(
    source_run_id: int,
    mention_count: int,
    sentiment_breakdown: dict,
    top_alternatives: list[dict],
    recurring_themes: list[str],
) -> int:
    with new_session() as session:
        run = session.get(ResearchRun, source_run_id)
        if run is None:
            raise ValueError(f"research_run {source_run_id} not found")
        summary = VoiceOfCustomerSummary(
            property_id=run.property_id,
            mention_count=mention_count,
            sentiment_breakdown=sentiment_breakdown,
            top_alternatives=top_alternatives,
            recurring_themes=recurring_themes,
            source_run_id=source_run_id,
        )
        session.add(summary)
        session.flush()
        _append_change_log(session, run.property_id, "voc_summary", summary.id)
        session.commit()
        session.refresh(summary)
        return summary.id


# --- UI-only writes (narrow) -------------------------------------------------


def update_recommendation_status(recommendation_id: int, status: str) -> dict:
    if status not in {"pending", "approved", "dismissed"}:
        raise ValueError(f"invalid status: {status}")
    with new_session() as session:
        rec = session.get(Recommendation, recommendation_id)
        if rec is None:
            raise ValueError(f"recommendation {recommendation_id} not found")
        previous = rec.status
        rec.status = status
        rec.updated_at = _now()
        session.add(
            RecommendationEvent(
                recommendation_id=rec.id,
                event_type="status_changed",
                actor="human",
                previous_value={"status": previous},
                new_value={"status": status},
            )
        )
        session.commit()
        session.refresh(rec)
        return _recommendation_to_dict(rec)


def update_recommendation_priority(recommendation_id: int, priority: str) -> dict:
    if priority not in {"critical", "high", "medium", "low"}:
        raise ValueError(f"invalid priority: {priority}")
    with new_session() as session:
        rec = session.get(Recommendation, recommendation_id)
        if rec is None:
            raise ValueError(f"recommendation {recommendation_id} not found")
        previous = rec.priority
        rec.priority = priority
        rec.updated_at = _now()
        session.add(
            RecommendationEvent(
                recommendation_id=rec.id,
                event_type="priority_changed",
                actor="human",
                previous_value={"priority": previous},
                new_value={"priority": priority},
            )
        )
        session.commit()
        session.refresh(rec)
        return _recommendation_to_dict(rec)


# --- Shared reads -------------------------------------------------------------


def list_recommendations(
    property_ids: list[int],
    surface: str | None = None,
    signal_type: str | None = None,
    status: str | None = None,
    priority: str | None = None,
    estimated_effort: str | None = None,
    domain: str | None = None,
) -> list[dict]:
    with new_session() as session:
        stmt = (
            select(Recommendation)
            .where(Recommendation.property_id.in_(property_ids))
            .order_by(Recommendation.created_at.desc())
        )
        if surface:
            stmt = stmt.where(Recommendation.surface == surface)
        if signal_type:
            stmt = stmt.where(Recommendation.signal_type == signal_type)
        if status:
            stmt = stmt.where(Recommendation.status == status)
        if priority:
            stmt = stmt.where(Recommendation.priority == priority)
        if estimated_effort:
            stmt = stmt.where(Recommendation.estimated_effort == estimated_effort)
        if domain:
            stmt = stmt.where(Recommendation.company_domain == domain)
        return [_recommendation_to_dict(r) for r in session.scalars(stmt).all()]


def list_recommendation_domains(property_ids: list[int]) -> list[str]:
    """Distinct domains with at least one recommendation visible to the caller, for
    the UI's domain filter."""
    with new_session() as session:
        stmt = (
            select(Recommendation.company_domain)
            .where(Recommendation.property_id.in_(property_ids))
            .distinct()
            .order_by(Recommendation.company_domain)
        )
        return list(session.scalars(stmt).all())


def get_recommendation(recommendation_id: int, property_ids: list[int]) -> dict | None:
    with new_session() as session:
        rec = session.get(Recommendation, recommendation_id)
        if rec is None or rec.property_id not in property_ids:
            return None
        return _recommendation_to_dict(rec)


def list_recommendation_events(recommendation_id: int) -> list[dict]:
    with new_session() as session:
        stmt = (
            select(RecommendationEvent)
            .where(RecommendationEvent.recommendation_id == recommendation_id)
            .order_by(RecommendationEvent.created_at)
        )
        return [_event_to_dict(e) for e in session.scalars(stmt).all()]


def list_agent_runs(property_ids: list[int]) -> list[dict]:
    with new_session() as session:
        stmt = (
            select(AgentRun).where(AgentRun.property_id.in_(property_ids)).order_by(AgentRun.started_at.desc())
        )
        return [_run_to_dict(r) for r in session.scalars(stmt).all()]


def get_agent_run(run_id: int, property_ids: list[int] | None = None) -> dict | None:
    """`property_ids=None` skips the visibility check — for trusted internal callers
    (the agent pipeline reading back its own run) rather than an API request."""
    with new_session() as session:
        run = session.get(AgentRun, run_id)
        if run is None or (property_ids is not None and run.property_id not in property_ids):
            return None
        data = _run_to_dict(run)
        data["findings"] = [_finding_to_dict(f) for f in run.findings]
        data["recommendations"] = [_recommendation_to_dict(r) for r in run.recommendations]
        data["reddit_mentions"] = [_reddit_mention_to_dict(m) for m in run.reddit_mentions]
        data["audit_run"] = None
        if run.audit_run_id is not None:
            audit_run = session.get(AuditRun, run.audit_run_id)
            if audit_run is not None:
                data["audit_run"] = _audit_run_to_dict(audit_run)
        return data


def create_share_token(run_id: int) -> str | None:
    """Mints (or returns the existing) public share token for a run —
    idempotent, so calling this twice for the same run doesn't invalidate a
    link someone's already sent out. Returns None if the run doesn't exist;
    callers are expected to have already checked visibility (this doesn't
    take property_ids, same as the ApiKey/Invite generators below it in
    spirit — it's a plain mutation, not an access-controlled read)."""
    import secrets

    with new_session() as session:
        run = session.get(AgentRun, run_id)
        if run is None:
            return None
        if run.share_token is None:
            run.share_token = secrets.token_urlsafe(24)
            session.commit()
        return run.share_token


def revoke_share_token(run_id: int) -> None:
    with new_session() as session:
        run = session.get(AgentRun, run_id)
        if run is not None and run.share_token is not None:
            run.share_token = None
            session.commit()


def get_agent_run_id_by_share_token(token: str) -> int | None:
    """The one lookup the public, unauthenticated report route is allowed to
    do — token possession is the entire access check (api/public.py)."""
    with new_session() as session:
        return session.execute(select(AgentRun.id).where(AgentRun.share_token == token)).scalar_one_or_none()


def link_audit_run_to_agent_run(agent_run_id: int, audit_run_id: int) -> None:
    """Ties the Audit Framework run triggered as a synthetic final stage of an AEO
    agent run (see agent/run.py) back to that run — see AgentRun.audit_run_id."""
    with new_session() as session:
        run = session.get(AgentRun, agent_run_id)
        if run is None:
            raise ValueError(f"agent_run {agent_run_id} not found")
        run.audit_run_id = audit_run_id
        session.commit()


def save_analyst_report(agent_run_id: int, report: dict) -> None:
    """Persists the LLM-generated executive report (agent/tools/aeo_analyst.py) —
    a separate write from complete_agent_run since generation happens after the
    linked AuditRun exists but is called independently of run status."""
    with new_session() as session:
        run = session.get(AgentRun, agent_run_id)
        if run is None:
            raise ValueError(f"agent_run {agent_run_id} not found")
        run.analyst_report = report
        session.commit()


def save_report_object_key(agent_run_id: int, object_key: str) -> None:
    """Records where an archived report snapshot landed in object storage (see
    core/spaces_client.py) — a separate write from save_analyst_report since the
    upload is optional/best-effort and happens after the DB write already
    succeeded."""
    with new_session() as session:
        run = session.get(AgentRun, agent_run_id)
        if run is None:
            raise ValueError(f"agent_run {agent_run_id} not found")
        run.report_object_key = object_key
        session.commit()


def _llm_usage_to_dict(usage: LlmUsage) -> dict:
    return {
        "id": usage.id,
        "run_id": usage.run_id,
        "team_id": usage.team_id,
        "user_id": usage.user_id,
        "provider": usage.provider,
        "model": usage.model,
        "purpose": usage.purpose,
        "input_tokens": usage.input_tokens,
        "output_tokens": usage.output_tokens,
        "estimated_cost_usd": usage.estimated_cost_usd,
        "created_at": usage.created_at,
    }


def record_llm_usage(
    run_id: int, provider: str, model: str, purpose: str, input_tokens: int, output_tokens: int
) -> None:
    """One row per LLM call — team_id/user_id are denormalized from the parent
    AgentRun at record time (see LlmUsage's own docstring), not passed in by the
    caller, so every call site only ever needs run_id, same as
    record_audit_finding/save_analyst_report. Cost is computed here via
    llm_pricing.py, not by the caller, so every call site can't drift on the
    formula."""
    from open_aeo.llm_pricing import estimate_cost_usd

    with new_session() as session:
        run = session.get(AgentRun, run_id)
        if run is None:
            raise ValueError(f"agent_run {run_id} not found")
        usage = LlmUsage(
            run_id=run_id,
            team_id=run.team_id,
            user_id=run.triggered_by_user_id,
            provider=provider,
            model=model,
            purpose=purpose,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            estimated_cost_usd=estimate_cost_usd(provider, model, input_tokens, output_tokens),
        )
        session.add(usage)
        session.commit()


def list_llm_usage_for_run(run_id: int) -> list[dict]:
    with new_session() as session:
        rows = session.scalars(select(LlmUsage).where(LlmUsage.run_id == run_id)).all()
        return [_llm_usage_to_dict(r) for r in rows]


def _empty_usage_bucket() -> dict:
    return {"calls": 0, "input_tokens": 0, "output_tokens": 0, "estimated_cost_usd": 0.0}


def _add_to_bucket(bucket: dict, row: LlmUsage) -> None:
    bucket["calls"] += 1
    bucket["input_tokens"] += row.input_tokens
    bucket["output_tokens"] += row.output_tokens
    bucket["estimated_cost_usd"] = round(bucket["estimated_cost_usd"] + row.estimated_cost_usd, 6)


def summarize_llm_usage(team_ids: list[int], user_id: int | None = None) -> dict:
    """Aggregate token/cost totals, optionally narrowed to one user within those
    teams — the same data GET /api/admin/llm-usage (per-user or platform-wide,
    depending on whether user_id is given) reads from. Grouped in Python, not SQL
    GROUP BY: call volume here is a handful of rows per scan, not a hot path, and
    this keeps the aggregation trivially testable against plain dicts.

    Grouped two ways from the same pass over the rows: by_purpose (which
    pipeline stage — citation_check/sentiment_scoring/aeo_analyst) and
    by_provider (which vendor — gemini/anthropic/perplexity/openrouter), since
    "what's this costing per stage" and "what's this costing per LLM" are both
    real questions and neither subsumes the other (e.g. citation_check alone
    spans three providers)."""
    with new_session() as session:
        stmt = select(LlmUsage).where(LlmUsage.team_id.in_(team_ids))
        if user_id is not None:
            stmt = stmt.where(LlmUsage.user_id == user_id)
        rows = session.scalars(stmt).all()

        by_purpose: dict[str, dict] = {}
        by_provider: dict[str, dict] = {}
        for r in rows:
            _add_to_bucket(by_purpose.setdefault(r.purpose, _empty_usage_bucket()), r)
            _add_to_bucket(by_provider.setdefault(r.provider, _empty_usage_bucket()), r)

        return {
            "total_calls": len(rows),
            "total_input_tokens": sum(r.input_tokens for r in rows),
            "total_output_tokens": sum(r.output_tokens for r in rows),
            "total_estimated_cost_usd": round(sum(r.estimated_cost_usd for r in rows), 6),
            "by_purpose": by_purpose,
            "by_provider": by_provider,
        }


def record_audit_run(
    company_name: str,
    company_domain: str,
    competitors: list[str],
    mode: str,
    overall_score: float,
    overall_verdict: str,
    category_scores: list[dict],
    team_id: int,
    property_id: int,
    check_results: list[dict] | None = None,
    recommendations: list[dict] | None = None,
    visited_urls: list[dict] | None = None,
    citation_findings: list[dict] | None = None,
) -> int:
    with new_session() as session:
        run = AuditRun(
            team_id=team_id,
            property_id=property_id,
            company_name=company_name,
            company_domain=company_domain,
            competitors=competitors,
            mode=mode,
            overall_score=overall_score,
            overall_verdict=overall_verdict,
            category_scores=category_scores,
            check_results=check_results or [],
            recommendations=recommendations or [],
            visited_urls=visited_urls or [],
            citation_findings=citation_findings or [],
        )
        session.add(run)
        session.commit()
        session.refresh(run)
        return run.id


def list_audit_runs(property_ids: list[int], limit: int = 50) -> list[dict]:
    with new_session() as session:
        stmt = (
            select(AuditRun)
            .where(AuditRun.property_id.in_(property_ids))
            .order_by(AuditRun.created_at.desc())
            .limit(limit)
        )
        return [_audit_run_to_dict(r) for r in session.scalars(stmt).all()]


def get_audit_run(run_id: int, property_ids: list[int] | None = None) -> dict | None:
    """`property_ids=None` skips the visibility check — for trusted internal callers
    (report generation, which does its own visibility check before calling in)."""
    with new_session() as session:
        run = session.get(AuditRun, run_id)
        if run is None or (property_ids is not None and run.property_id not in property_ids):
            return None
        return _audit_run_to_dict(run)


# --- Grounding Loop (Research & Intelligence / Target Audience) ----------------


def summarize_competitor_mentions(property_id: int) -> dict:
    """Rolls up AuditFinding.competitor_mentioned across every AgentRun this
    property has had — real, already-collected citation-check evidence of which
    competitors show up instead of this company, not a new fetch. Returns
    {competitor_name: mention_count}, most-mentioned first isn't enforced here (the
    caller/writer tool decides ordering)."""
    with new_session() as session:
        run_ids = list(session.scalars(select(AgentRun.id).where(AgentRun.property_id == property_id)))
        if not run_ids:
            return {}
        findings = session.scalars(select(AuditFinding).where(AuditFinding.run_id.in_(run_ids))).all()
        counts: dict[str, int] = {}
        for finding in findings:
            for name in finding.competitor_mentioned:
                counts[name] = counts.get(name, 0) + 1
        return counts


def list_reddit_mentions_for_property(property_id: int) -> list[dict]:
    """Every RedditMention recorded across this property's AgentRuns — real
    Voice-of-Customer-shaped data the AEO pipeline's reddit_mention_agent already
    wrote, read here for voice_of_customer_agent to synthesize rather than
    re-collect."""
    with new_session() as session:
        run_ids = list(session.scalars(select(AgentRun.id).where(AgentRun.property_id == property_id)))
        if not run_ids:
            return []
        stmt = (
            select(RedditMention)
            .where(RedditMention.run_id.in_(run_ids))
            .order_by(RedditMention.created_at.desc())
        )
        return [_reddit_mention_to_dict(m) for m in session.scalars(stmt).all()]


def list_icps_for_property(property_id: int) -> list[dict]:
    with new_session() as session:
        icps = session.scalars(
            select(Icp).where(Icp.property_id == property_id).order_by(Icp.created_at.desc())
        ).all()
        result = []
        for icp in icps:
            data = _icp_to_dict(icp)
            personas = session.scalars(
                select(Persona).where(Persona.icp_id == icp.id).order_by(Persona.created_at)
            ).all()
            data["personas"] = [_persona_to_dict(p) for p in personas]
            result.append(data)
        return result


def list_competitive_signals_for_property(property_id: int) -> list[dict]:
    with new_session() as session:
        stmt = (
            select(CompetitiveSignal)
            .where(CompetitiveSignal.property_id == property_id)
            .order_by(CompetitiveSignal.created_at.desc())
        )
        return [_competitive_signal_to_dict(s) for s in session.scalars(stmt).all()]


def get_latest_voc_summary(property_id: int) -> dict | None:
    with new_session() as session:
        stmt = (
            select(VoiceOfCustomerSummary)
            .where(VoiceOfCustomerSummary.property_id == property_id)
            .order_by(VoiceOfCustomerSummary.created_at.desc())
            .limit(1)
        )
        summary = session.scalars(stmt).first()
        return _voc_summary_to_dict(summary) if summary is not None else None


def list_research_runs(property_ids: list[int]) -> list[dict]:
    with new_session() as session:
        stmt = (
            select(ResearchRun)
            .where(ResearchRun.property_id.in_(property_ids))
            .order_by(ResearchRun.started_at.desc())
        )
        return [_research_run_to_dict(r) for r in session.scalars(stmt).all()]


def get_research_run(run_id: int, property_ids: list[int] | None = None) -> dict | None:
    """`property_ids=None` skips the visibility check — for trusted internal callers
    (the research pipeline reading back its own run), same pattern as
    get_agent_run."""
    with new_session() as session:
        run = session.get(ResearchRun, run_id)
        if run is None or (property_ids is not None and run.property_id not in property_ids):
            return None
        return _research_run_to_dict(run)


# --- Positioning & Messaging (Grounding Loop dependency + staleness) -----------

# The four entity_types Positioning depends on — a Positioning is stale iff a
# newer CoreChangeLog row than its own generated_at_change_log_id exists for any
# of these, scoped to the same property. Kept as a named constant since both
# get_latest_change_log_id and the staleness comparison in get_current_positioning/
# list_positioning_history need the exact same set.
POSITIONING_DEPENDENCY_ENTITY_TYPES = ("icp", "persona", "competitive_signal", "voc_summary")


def get_latest_change_log_id(property_id: int) -> int:
    """The CoreChangeLog high-water mark for this property's Positioning
    dependencies — 0 if none exist yet (a property with no Grounding Loop data).
    Used both to snapshot a new Positioning's generation point and to check an
    existing one's staleness against the current mark."""
    with new_session() as session:
        stmt = select(CoreChangeLog.id).where(
            CoreChangeLog.property_id == property_id,
            CoreChangeLog.entity_type.in_(POSITIONING_DEPENDENCY_ENTITY_TYPES),
        )
        ids = list(session.scalars(stmt))
        return max(ids) if ids else 0


def create_positioning_run(trigger: str, team_id: int, property_id: int) -> int:
    with new_session() as session:
        run = PositioningRun(team_id=team_id, property_id=property_id, trigger=trigger, status="running")
        session.add(run)
        session.commit()
        session.refresh(run)
        return run.id


def complete_positioning_run(
    run_id: int, status: str, summary: dict | None = None, error: str | None = None
) -> None:
    with new_session() as session:
        run = session.get(PositioningRun, run_id)
        if run is None:
            raise ValueError(f"positioning_run {run_id} not found")
        run.status = status
        run.summary = summary
        run.error = error
        run.completed_at = _now()
        session.commit()


def update_positioning_run_stage(run_id: int, stage: str) -> None:
    with new_session() as session:
        run = session.get(PositioningRun, run_id)
        if run is None:
            raise ValueError(f"positioning_run {run_id} not found")
        run.current_stage = stage
        session.commit()


def create_positioning(
    source_run_id: int,
    value_proposition: str,
    differentiation_points: list[dict],
    messaging_pillars: list[dict],
    generated_at_change_log_id: int,
    target_icp_id: int | None = None,
) -> int:
    """property_id is resolved from source_run_id's PositioningRun, same pattern
    every other Grounding Loop writer already uses. Also appends its own
    CoreChangeLog row (entity_type="positioning") — not consumed by anything yet,
    but registers Positioning in the same general mechanism so a future Content
    Production entity can depend on Positioning changes the same way Positioning
    depends on Grounding Loop changes."""
    with new_session() as session:
        run = session.get(PositioningRun, source_run_id)
        if run is None:
            raise ValueError(f"positioning_run {source_run_id} not found")
        positioning = Positioning(
            property_id=run.property_id,
            value_proposition=value_proposition,
            differentiation_points=differentiation_points,
            messaging_pillars=messaging_pillars,
            target_icp_id=target_icp_id,
            generated_at_change_log_id=generated_at_change_log_id,
            source_run_id=source_run_id,
        )
        session.add(positioning)
        session.flush()
        _append_change_log(session, run.property_id, "positioning", positioning.id)
        session.commit()
        session.refresh(positioning)
        return positioning.id


def get_current_positioning(property_id: int) -> dict | None:
    """The most recent Positioning for this property, with is_stale computed
    against the current change-log high-water mark — not a persisted status
    column (see Positioning.generated_at_change_log_id's docstring)."""
    with new_session() as session:
        stmt = (
            select(Positioning)
            .where(Positioning.property_id == property_id)
            .order_by(Positioning.created_at.desc())
            .limit(1)
        )
        positioning = session.scalars(stmt).first()
        if positioning is None:
            return None
        data = _positioning_to_dict(positioning)
        data["is_stale"] = get_latest_change_log_id(property_id) > positioning.generated_at_change_log_id
        return data


def list_positioning_history(property_id: int) -> list[dict]:
    """Every Positioning ever generated for this property, newest first, each
    with its own computed is_stale — a past Positioning is naturally always
    stale once a newer one exists, no special-casing needed since both compare
    against the same current high-water mark."""
    with new_session() as session:
        stmt = (
            select(Positioning)
            .where(Positioning.property_id == property_id)
            .order_by(Positioning.created_at.desc())
        )
        current_mark = get_latest_change_log_id(property_id)
        results = []
        for positioning in session.scalars(stmt).all():
            data = _positioning_to_dict(positioning)
            data["is_stale"] = current_mark > positioning.generated_at_change_log_id
            results.append(data)
        return results


def list_positioning_runs(property_ids: list[int]) -> list[dict]:
    with new_session() as session:
        stmt = (
            select(PositioningRun)
            .where(PositioningRun.property_id.in_(property_ids))
            .order_by(PositioningRun.started_at.desc())
        )
        return [_positioning_run_to_dict(r) for r in session.scalars(stmt).all()]


def get_positioning_run(run_id: int, property_ids: list[int] | None = None) -> dict | None:
    """`property_ids=None` skips the visibility check — for trusted internal
    callers (the positioning pipeline reading back its own run), same pattern as
    get_research_run."""
    with new_session() as session:
        run = session.get(PositioningRun, run_id)
        if run is None or (property_ids is not None and run.property_id not in property_ids):
            return None
        return _positioning_run_to_dict(run)
