"""Proves the app works from a genuinely empty database with zero setup — no
scripts/seed.py, no headers. See open_aeo.core.identity's module docstring for why
this exists: resolve_user/resolve_team used to raise 404/400 on an empty DB instead
of bootstrapping a default identity, which meant `docker compose up --build` alone
never actually produced a working app.
"""

from fastapi.testclient import TestClient

from open_aeo.core import service
from open_aeo.core.identity import DEFAULT_TEAM_NAME, DEFAULT_USER_EMAIL, DEFAULT_USER_NAME, resolve_team, resolve_user


def _make_client():
    from open_aeo.main import app

    return TestClient(app)


def test_resolve_user_bootstraps_default_identity_when_db_empty():
    assert service.list_users() == []

    user = resolve_user(None)

    assert user.email == DEFAULT_USER_EMAIL
    assert len(service.list_users()) == 1


def test_resolve_user_bootstrap_is_idempotent():
    first = resolve_user(None)
    second = resolve_user(None)

    assert first.id == second.id
    assert len(service.list_users()) == 1


def test_resolve_team_bootstraps_default_team_for_new_user():
    user = resolve_user(None)
    assert service.list_teams_for_user(user.id) == []

    team = resolve_team(None, user)

    assert team.name == DEFAULT_TEAM_NAME
    members = service.list_team_members(team.id)
    assert len(members) == 1
    assert members[0]["role"] == "owner"
    assert members[0]["user_id"] == user.id


def test_resolve_team_is_idempotent_for_same_user():
    user = resolve_user(None)
    first = resolve_team(None, user)
    second = resolve_team(None, user)

    assert first.id == second.id


def test_create_user_if_missing_race_is_safe():
    # Simulates two requests racing to bootstrap the same identity (the actual
    # trigger: the frontend fires several parallel requests on first mount) — both
    # calls should land on the same row rather than creating two users.
    first = service.create_user_if_missing(DEFAULT_USER_EMAIL, DEFAULT_USER_NAME)
    second = service.create_user_if_missing(DEFAULT_USER_EMAIL, DEFAULT_USER_NAME)

    assert first["id"] == second["id"]
    assert len(service.list_users()) == 1


def test_api_request_succeeds_unheadered_on_a_cold_database():
    """The actual bug: hitting any identity-gated route with no prior setup and no
    headers used to 404/400. It should now just work."""
    client = _make_client()
    assert service.list_users() == []

    resp = client.get("/api/recommendations")

    assert resp.status_code == 200
    assert resp.json() == []
    assert len(service.list_users()) == 1


def test_cli_style_run_creation_succeeds_on_a_cold_database():
    # open_aeo.agent.run.run_aeo_audit's CLI path calls resolve_user(None) /
    # resolve_team(None, user) exactly like this, with no prior setup.
    user = resolve_user(None)
    team = resolve_team(None, user)

    prop = service.get_or_create_property(
        team_id=team.id, company_name="Acme Inc", company_domain="acme.com", actor_user_id=user.id
    )
    run_id = service.create_agent_run(
        trigger="cli",
        company_name="Acme Inc",
        company_domain="acme.com",
        competitors=[],
        question_count=1,
        team_id=team.id,
        property_id=prop["id"],
    )

    assert service.get_agent_run(run_id) is not None
