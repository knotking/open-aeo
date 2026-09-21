from fastapi.testclient import TestClient

from tests.conftest import seed_default_team
from open_aeo.core import service
from open_aeo.core.identity import DEFAULT_USER_EMAIL


def _make_client():
    from open_aeo.main import app

    return TestClient(app)


def test_identity_bootstraps_default_user_on_empty_db():
    client = _make_client()
    resp = client.get("/api/identity")
    assert resp.status_code == 200
    body = resp.json()
    assert body["user"]["email"] == DEFAULT_USER_EMAIL
    assert len(body["teams"]) == 1
    assert body["active_team_id"] == body["teams"][0]["id"]


def test_list_users_and_teams():
    client = _make_client()
    # Nothing exists until an identity-gated request triggers the bootstrap.
    assert client.get("/api/users").json() == []

    client.get("/api/identity")

    assert len(client.get("/api/users").json()) == 1
    assert len(client.get("/api/teams").json()) == 1


def test_create_team_via_api():
    user, _ = seed_default_team()
    client = _make_client()

    resp = client.post("/api/teams", json={"name": "New Team"}, headers={"X-Open-Aeo-User-Id": str(user["id"])})
    assert resp.status_code == 200
    assert resp.json()["slug"] == "new-team"

    resp = client.get("/api/teams", headers={"X-Open-Aeo-User-Id": str(user["id"])})
    assert len(resp.json()) == 2


def test_add_and_remove_team_member():
    owner, team = seed_default_team()
    client = _make_client()
    headers = {"X-Open-Aeo-User-Id": str(owner["id"]), "X-Open-Aeo-Team-Id": str(team["id"])}

    resp = client.post(
        f"/api/teams/{team['id']}/members",
        json={"email": "newperson@example.com", "role": "member"},
        headers=headers,
    )
    assert resp.status_code == 200
    new_member_id = resp.json()["user_id"]

    resp = client.get(f"/api/teams/{team['id']}/members", headers=headers)
    assert len(resp.json()) == 2

    resp = client.delete(f"/api/teams/{team['id']}/members/{new_member_id}", headers=headers)
    assert resp.status_code == 204

    resp = client.get(f"/api/teams/{team['id']}/members", headers=headers)
    assert len(resp.json()) == 1


def test_non_admin_cannot_add_member():
    owner, team = seed_default_team()
    client = _make_client()
    headers = {"X-Open-Aeo-User-Id": str(owner["id"])}

    member = service.add_team_member(team["id"], email="plain@example.com", role="member", actor_user_id=owner["id"])

    resp = client.post(
        f"/api/teams/{team['id']}/members",
        json={"email": "third@example.com", "role": "member"},
        headers={"X-Open-Aeo-User-Id": str(member["user_id"])},
    )
    assert resp.status_code == 403
