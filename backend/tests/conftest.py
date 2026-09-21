import pytest

import open_aeo.core.db as db_module
from open_aeo import evidence_log


def seed_default_team():
    """Idempotent within a test: returns the first existing user/team, creating one
    (distinct from open_aeo.core.identity's own auto-bootstrapped default — a
    different email — so tests that want a *known* team/property don't collide with
    whatever an unheadered request under test might separately bootstrap) if none
    exists yet. Gives test helpers that call service functions directly (not through
    the API) a real team_id/property_id to use.
    """
    from open_aeo.core import service

    users = service.list_users()
    user = users[0] if users else service.create_user_if_missing("test@example.com", "Test User")
    teams = service.list_teams_for_user(user["id"])
    team = teams[0] if teams else service.create_team("Test Team", owner_user_id=user["id"])
    return user, team


def seed_default_property(company_domain="acme.com", company_name="Acme Inc"):
    """Idempotent per (team, domain): the default team's Property for this domain,
    creating it if missing."""
    from open_aeo.core import service

    user, team = seed_default_team()
    return service.get_or_create_property(
        team_id=team["id"], company_name=company_name, company_domain=company_domain, actor_user_id=user["id"]
    )


def promote_to_admin(user_id: int) -> None:
    """Sets User.role="admin" directly — seed_default_team()'s user (and any
    invite-created user) defaults to role="member" (see core/models.py's
    User.role docstring); tests exercising an admin-only endpoint need a real
    admin identity rather than relying on the headerless-bootstrap-happens-
    to-be-admin ordering some other tests lean on."""
    import open_aeo.core.db as db_module
    from open_aeo.core.models import User

    with db_module.new_session() as session:
        user = session.get(User, user_id)
        user.role = "admin"
        session.commit()


@pytest.fixture(autouse=True)
def isolated_evidence_log():
    """Resets the evidence_log ContextVar before each test — pytest runs tests
    sequentially in one OS thread, so without this a start()/record() from one test
    would otherwise leak into the next (ContextVars aren't per-test-function)."""
    evidence_log.reset()
    yield
    evidence_log.reset()


@pytest.fixture(autouse=True)
def isolated_db(tmp_path, monkeypatch):
    """Point the Core at a fresh SQLite file per test, resetting the module-level
    engine/session singletons so each test is fully isolated. Deliberately does NOT
    seed a default user/team — open_aeo.core.identity's resolve_user/resolve_team
    bootstrap their own default identity when a request needs one and finds none, so
    a test can start from a genuinely empty DB and still exercise real behavior (see
    test_identity_bootstrap.py). Tests that want a specific, known identity instead
    should call seed_default_team()/seed_default_property() themselves.
    """
    test_db_path = tmp_path / "open_aeo_test.db"
    monkeypatch.setattr(db_module, "_engine", None)
    monkeypatch.setattr(db_module, "_SessionLocal", None)

    import open_aeo.config as config_module

    monkeypatch.setattr(config_module, "DB_PATH", test_db_path)
    monkeypatch.setattr(db_module, "DB_PATH", test_db_path)
    # Force-disable DATABASE_URL for every test, regardless of what's in the
    # environment/.env — get_engine() prefers it over DB_PATH above whenever
    # it's set, so without this, a DATABASE_URL left set anywhere (a stray
    # export, a real Postgres URL in .env) would silently redirect the entire
    # test suite at a real remote database instead of the isolated SQLite file
    # this fixture just set up. Confirmed the hard way once already — see
    # backend/.env's own comment on why DATABASE_URL stays commented out there.
    monkeypatch.setattr(config_module, "DATABASE_URL", "")
    monkeypatch.setattr(db_module, "DATABASE_URL", "")

    db_module.init_db()
    yield
