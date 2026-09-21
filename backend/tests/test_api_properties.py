from fastapi.testclient import TestClient

from open_aeo.core import service


def _make_client():
    from open_aeo.main import app

    return TestClient(app)


def _two_teams():
    alice = service.create_user_if_missing("alice@example.com", "Alice")
    bob = service.create_user_if_missing("bob@example.com", "Bob")
    team_a = service.create_team("Team A", owner_user_id=alice["id"])
    team_b = service.create_team("Team B", owner_user_id=bob["id"])
    return alice, bob, team_a, team_b


def _headers(user_id, team_id=None):
    h = {"X-Open-Aeo-User-Id": str(user_id)}
    if team_id is not None:
        h["X-Open-Aeo-Team-Id"] = str(team_id)
    return h


def test_list_properties_visible_to_owning_team_only():
    alice, bob, team_a, team_b = _two_teams()
    prop = service.get_or_create_property(team_a["id"], "Acme Inc", "acme.com", actor_user_id=alice["id"])

    client = _make_client()
    resp = client.get("/api/properties", headers=_headers(alice["id"]))
    assert len(resp.json()) == 1
    assert resp.json()[0]["public_id"] == prop["public_id"]

    resp = client.get("/api/properties", headers=_headers(bob["id"]))
    assert resp.json() == []


def test_get_property_404_when_not_visible():
    alice, bob, team_a, team_b = _two_teams()
    prop = service.get_or_create_property(team_a["id"], "Acme Inc", "acme.com", actor_user_id=alice["id"])

    client = _make_client()
    resp = client.get(f"/api/properties/{prop['public_id']}", headers=_headers(bob["id"]))
    assert resp.status_code == 404

    resp = client.get(f"/api/properties/{prop['public_id']}", headers=_headers(alice["id"]))
    assert resp.status_code == 200
    assert resp.json()["access"] == "owned"


def test_patch_settings_updates_schedule_and_weights():
    alice, _bob, team_a, _team_b = _two_teams()
    prop = service.get_or_create_property(team_a["id"], "Acme Inc", "acme.com", actor_user_id=alice["id"])

    client = _make_client()
    resp = client.patch(
        f"/api/properties/{prop['public_id']}/settings",
        json={"schedule_frequency": "weekly", "category_weight_overrides": {"crawlability": 30}},
        headers=_headers(alice["id"]),
    )

    assert resp.status_code == 200
    body = resp.json()
    assert body["schedule_frequency"] == "weekly"
    assert body["category_weight_overrides"] == {"crawlability": 30}


def test_patch_settings_rejects_unknown_category_id():
    alice, _bob, team_a, _team_b = _two_teams()
    prop = service.get_or_create_property(team_a["id"], "Acme Inc", "acme.com", actor_user_id=alice["id"])

    client = _make_client()
    resp = client.patch(
        f"/api/properties/{prop['public_id']}/settings",
        json={"category_weight_overrides": {"not_a_real_category": 30}},
        headers=_headers(alice["id"]),
    )

    assert resp.status_code == 400


def test_patch_settings_404_when_not_visible():
    alice, bob, team_a, _team_b = _two_teams()
    prop = service.get_or_create_property(team_a["id"], "Acme Inc", "acme.com", actor_user_id=alice["id"])

    client = _make_client()
    resp = client.patch(
        f"/api/properties/{prop['public_id']}/settings",
        json={"schedule_frequency": "daily"},
        headers=_headers(bob["id"]),
    )

    assert resp.status_code == 404


def test_share_and_unshare_property():
    alice, bob, team_a, team_b = _two_teams()
    prop = service.get_or_create_property(team_a["id"], "Acme Inc", "acme.com", actor_user_id=alice["id"])

    client = _make_client()
    resp = client.post(
        f"/api/properties/{prop['public_id']}/shares",
        json={"team_id": team_b["id"]},
        headers=_headers(alice["id"], team_a["id"]),
    )
    assert resp.status_code == 201

    resp = client.get("/api/properties", headers=_headers(bob["id"]))
    assert len(resp.json()) == 1
    assert resp.json()[0]["access"] == "shared"

    resp = client.get(f"/api/properties/{prop['public_id']}", headers=_headers(bob["id"]))
    assert resp.status_code == 200
    assert len(resp.json()["shares"]) == 1

    resp = client.delete(
        f"/api/properties/{prop['public_id']}/shares/{team_b['id']}",
        headers=_headers(alice["id"], team_a["id"]),
    )
    assert resp.status_code == 204

    resp = client.get("/api/properties", headers=_headers(bob["id"]))
    assert resp.json() == []


def test_non_owner_cannot_share_property():
    alice, bob, team_a, team_b = _two_teams()
    prop = service.get_or_create_property(team_a["id"], "Acme Inc", "acme.com", actor_user_id=alice["id"])

    client = _make_client()
    resp = client.post(
        f"/api/properties/{prop['public_id']}/shares",
        json={"team_id": team_a["id"]},
        headers=_headers(bob["id"], team_b["id"]),
    )
    assert resp.status_code == 400


def test_property_timeline_merges_and_orders_entries():
    alice, bob, team_a, team_b = _two_teams()
    prop = service.get_or_create_property(team_a["id"], "Acme Inc", "acme.com", actor_user_id=alice["id"])
    service.create_agent_run(
        trigger="cli",
        company_name="Acme Inc",
        company_domain="acme.com",
        competitors=[],
        question_count=1,
        team_id=team_a["id"],
        property_id=prop["id"],
    )
    service.record_audit_run(
        company_name="Acme Inc",
        company_domain="acme.com",
        competitors=[],
        mode="quick",
        overall_score=10.0,
        overall_verdict="critical",
        category_scores=[],
        team_id=team_a["id"],
        property_id=prop["id"],
    )

    client = _make_client()
    resp = client.get(f"/api/properties/{prop['public_id']}/timeline", headers=_headers(alice["id"]))
    assert resp.status_code == 200
    kinds = {e["kind"] for e in resp.json()}
    assert kinds == {"aeo_run", "audit_run"}

    resp = client.get(f"/api/properties/{prop['public_id']}/timeline", headers=_headers(bob["id"]))
    assert resp.status_code == 404


def test_property_report_html_and_json():
    alice, _bob, team_a, _team_b = _two_teams()
    prop = service.get_or_create_property(team_a["id"], "Acme Inc", "acme.com", actor_user_id=alice["id"])
    service.create_agent_run(
        trigger="cli",
        company_name="Acme Inc",
        company_domain="acme.com",
        competitors=[],
        question_count=1,
        team_id=team_a["id"],
        property_id=prop["id"],
    )
    service.record_audit_run(
        company_name="Acme Inc",
        company_domain="acme.com",
        competitors=[],
        mode="quick",
        overall_score=10.0,
        overall_verdict="critical",
        category_scores=[],
        team_id=team_a["id"],
        property_id=prop["id"],
    )

    client = _make_client()
    html_resp = client.get(f"/api/properties/{prop['public_id']}/report", headers=_headers(alice["id"]))
    json_resp = client.get(
        f"/api/properties/{prop['public_id']}/report", params={"format": "json"}, headers=_headers(alice["id"])
    )

    assert html_resp.status_code == 200
    assert "text/html" in html_resp.headers["content-type"]
    assert "acme.com" in html_resp.text

    assert json_resp.status_code == 200
    assert json_resp.json()["property"]["company_domain"] == "acme.com"
    assert json_resp.json()["latest_audit_run"]["overall_score"] == 10.0


def test_property_report_level_simple_trims_json_and_html():
    alice, _bob, team_a, _team_b = _two_teams()
    prop = service.get_or_create_property(team_a["id"], "Acme Inc", "acme.com", actor_user_id=alice["id"])
    service.create_agent_run(
        trigger="cli", company_name="Acme Inc", company_domain="acme.com", competitors=[],
        question_count=1, team_id=team_a["id"], property_id=prop["id"],
    )
    service.record_audit_run(
        company_name="Acme Inc", company_domain="acme.com", competitors=[], mode="quick",
        overall_score=10.0, overall_verdict="critical", category_scores=[
            {"id": "crawlability", "name": "Crawlability", "score": 10.0, "verdict": "critical", "weight": 10}
        ],
        team_id=team_a["id"], property_id=prop["id"],
    )

    client = _make_client()
    json_resp = client.get(
        f"/api/properties/{prop['public_id']}/report", params={"format": "json", "level": "simple"},
        headers=_headers(alice["id"]),
    )
    html_resp = client.get(
        f"/api/properties/{prop['public_id']}/report", params={"level": "simple"}, headers=_headers(alice["id"]),
    )

    assert json_resp.status_code == 200
    body = json_resp.json()
    assert body["property"]["company_domain"] == "acme.com"
    assert "categories" not in body["latest_audit_run"]

    assert "Full reports" not in html_resp.text


def test_property_report_404_when_not_visible():
    alice, bob, team_a, _team_b = _two_teams()
    prop = service.get_or_create_property(team_a["id"], "Acme Inc", "acme.com", actor_user_id=alice["id"])

    client = _make_client()
    resp = client.get(f"/api/properties/{prop['public_id']}/report", headers=_headers(bob["id"]))
    assert resp.status_code == 404
