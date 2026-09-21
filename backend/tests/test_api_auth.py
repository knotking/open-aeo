from unittest.mock import patch

from fastapi.testclient import TestClient

from tests.conftest import promote_to_admin, seed_default_team
from open_aeo.core import service


def _make_client():
    from open_aeo.main import app

    return TestClient(app)


def test_create_invite_requires_admin():
    admin, team = seed_default_team()
    client = _make_client()

    resp = client.post(
        f"/api/admin/teams/{team['id']}/invites",
        json={"email": "invitee@example.com"},
        headers={"X-Open-Aeo-User-Id": str(admin["id"])},
    )
    assert resp.status_code == 403  # seed_default_team()'s user defaults to role="member"

    promote_to_admin(admin["id"])
    resp = client.post(
        f"/api/admin/teams/{team['id']}/invites",
        json={"email": "invitee@example.com"},
        headers={"X-Open-Aeo-User-Id": str(admin["id"])},
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["invite"]["email"] == "invitee@example.com"
    assert body["invite"]["team_id"] == team["id"]
    assert "token" in body and len(body["token"]) > 10


def test_create_invite_404_for_unknown_team():
    admin, _ = seed_default_team()
    promote_to_admin(admin["id"])
    client = _make_client()

    resp = client.post(
        "/api/admin/teams/999999/invites",
        json={"email": "invitee@example.com"},
        headers={"X-Open-Aeo-User-Id": str(admin["id"])},
    )
    assert resp.status_code == 404


def test_full_invite_accept_login_flow():
    admin, team = seed_default_team()
    promote_to_admin(admin["id"])
    client = _make_client()

    invite_resp = client.post(
        f"/api/admin/teams/{team['id']}/invites",
        json={"email": "newperson@example.com", "role": "member"},
        headers={"X-Open-Aeo-User-Id": str(admin["id"])},
    )
    token = invite_resp.json()["token"]

    accept_resp = client.post(
        f"/api/invites/{token}/accept",
        json={"display_name": "New Person", "password": "a-real-password"},
    )
    assert accept_resp.status_code == 201
    accept_body = accept_resp.json()
    assert accept_body["user"]["email"] == "newperson@example.com"
    assert accept_body["user"]["role"] == "member"
    issued_key = accept_body["api_key"]

    # The issued key actually authenticates against a real, member-facing
    # endpoint — not just returned, but usable.
    whoami = client.get("/api/identity", headers={"X-Api-Key": issued_key})
    assert whoami.status_code == 200
    assert whoami.json()["user"]["email"] == "newperson@example.com"

    # Accepting again fails — already accepted.
    second_accept = client.post(
        f"/api/invites/{token}/accept",
        json={"display_name": "New Person", "password": "a-real-password"},
    )
    assert second_accept.status_code == 400

    # Login with the password just set returns a fresh, different key.
    login_resp = client.post("/api/auth/login", json={"email": "newperson@example.com", "password": "a-real-password"})
    assert login_resp.status_code == 200
    login_key = login_resp.json()["api_key"]
    assert login_key != issued_key

    # The original invite-issued key was revoked by that login.
    stale = client.get("/api/identity", headers={"X-Api-Key": issued_key})
    assert stale.status_code == 401


def test_login_401_for_wrong_password():
    admin, team = seed_default_team()
    promote_to_admin(admin["id"])
    client = _make_client()
    invite_resp = client.post(
        f"/api/admin/teams/{team['id']}/invites",
        json={"email": "wrongpw@example.com"},
        headers={"X-Open-Aeo-User-Id": str(admin["id"])},
    )
    token = invite_resp.json()["token"]
    client.post(f"/api/invites/{token}/accept", json={"display_name": "X", "password": "correct-password"})

    resp = client.post("/api/auth/login", json={"email": "wrongpw@example.com", "password": "wrong-password"})
    assert resp.status_code == 401


def test_accept_invite_400_for_bad_token():
    client = _make_client()
    resp = client.post("/api/invites/not-a-real-token/accept", json={"display_name": "X", "password": "y"})
    assert resp.status_code == 400


def test_api_key_takes_precedence_over_spoofable_headers():
    """A member authenticated via a real API key can't have their team
    overridden by a client-supplied X-Open-Aeo-Team-Id header — see
    core/identity.py's get_current_team docstring."""
    admin, team = seed_default_team()
    promote_to_admin(admin["id"])
    client = _make_client()
    invite_resp = client.post(
        f"/api/admin/teams/{team['id']}/invites",
        json={"email": "spoofcheck@example.com"},
        headers={"X-Open-Aeo-User-Id": str(admin["id"])},
    )
    token = invite_resp.json()["token"]
    accept_resp = client.post(
        f"/api/invites/{token}/accept", json={"display_name": "X", "password": "pw123456"}
    )
    api_key = accept_resp.json()["api_key"]

    # Try to spoof a different team_id alongside the real key — the header
    # must be ignored; the resolved team stays this user's own. A genuinely
    # separate team+owner, not seed_default_team() again (which returns the
    # *same* team on a second call — see its own docstring).
    other_owner = service.create_user_if_missing("other-owner@example.com", "Other Owner")
    other_team = service.create_team("Other Team", owner_user_id=other_owner["id"])
    resp = client.get(
        "/api/teams",
        headers={"X-Api-Key": api_key, "X-Open-Aeo-Team-Id": str(other_team["id"])},
    )
    assert resp.status_code == 200
    team_ids = [t["id"] for t in resp.json()]
    assert team["id"] in team_ids
    assert other_team["id"] not in team_ids


def test_invalid_api_key_is_401():
    client = _make_client()
    resp = client.get("/api/identity", headers={"X-Api-Key": "tk_not-a-real-key"})
    assert resp.status_code == 401


def test_require_api_key_blocks_headerless_requests():
    """The actual switch that makes a public deploy safe — see config.py's
    REQUIRE_API_KEY docstring."""
    with patch("open_aeo.core.identity.REQUIRE_API_KEY", True):
        client = _make_client()
        resp = client.get("/api/identity")
        assert resp.status_code == 401


def test_require_api_key_still_allows_a_real_key():
    admin, team = seed_default_team()
    promote_to_admin(admin["id"])
    client = _make_client()
    invite_resp = client.post(
        f"/api/admin/teams/{team['id']}/invites",
        json={"email": "stillworks@example.com"},
        headers={"X-Open-Aeo-User-Id": str(admin["id"])},
    )
    token = invite_resp.json()["token"]
    api_key = client.post(
        f"/api/invites/{token}/accept", json={"display_name": "X", "password": "pw123456"}
    ).json()["api_key"]

    with patch("open_aeo.core.identity.REQUIRE_API_KEY", True):
        resp = client.get("/api/identity", headers={"X-Api-Key": api_key})
        assert resp.status_code == 200


def test_admin_reset_still_requires_admin_role():
    """POST /api/admin/reset had NO auth dependency at all before this change
    — regression-guard that it's actually gated now."""
    member, _team = seed_default_team()  # defaults to role="member"
    client = _make_client()

    resp = client.post("/api/admin/reset", headers={"X-Open-Aeo-User-Id": str(member["id"])})
    assert resp.status_code == 403
