from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from tests.conftest import seed_default_property, seed_default_team
from open_aeo.core import service


def _make_client():
    # Imported lazily, after the isolated_db fixture has already patched the DB path,
    # so the app's startup hook initializes against the test database.
    from open_aeo.main import app

    return TestClient(app)


def _seed_property_with_icp():
    prop = seed_default_property()
    _, team = seed_default_team()
    research_run_id = service.create_research_run(
        trigger="cli", competitors=[], team_id=team["id"], property_id=prop["id"]
    )
    service.create_icp(source_run_id=research_run_id, segment_name="Seg1", description="d", pain_points=[])
    return prop


def test_trigger_positioning_run_400_when_no_grounding_data():
    prop = seed_default_property()
    client = _make_client()

    resp = client.post(f"/api/properties/{prop['public_id']}/positioning", json={})

    assert resp.status_code == 400
    assert "run research" in resp.json()["detail"]


def test_trigger_positioning_run_404_for_unknown_property():
    client = _make_client()

    resp = client.post("/api/properties/does-not-exist/positioning", json={})

    assert resp.status_code == 404


def test_trigger_positioning_run_returns_202_when_grounding_data_exists():
    prop = _seed_property_with_icp()
    client = _make_client()

    # Patches the deferred import target in api/positioning.py so the background
    # thread's work is a no-op — same trick test_api_research.py already
    # established for this codebase's POST-trigger-with-background-thread routes.
    with patch("open_aeo.agent.positioning_run.run_positioning_pipeline", new=MagicMock()):
        resp = client.post(f"/api/properties/{prop['public_id']}/positioning", json={})

    assert resp.status_code == 202
    body = resp.json()
    assert body["status"] == "running"
    assert body["property_id"] == prop["id"]


def test_list_and_get_positioning_run():
    prop = _seed_property_with_icp()
    _, team = seed_default_team()
    run_id = service.create_positioning_run(trigger="cli", team_id=team["id"], property_id=prop["id"])
    client = _make_client()

    resp = client.get(f"/api/properties/{prop['public_id']}/positioning/runs")
    assert resp.status_code == 200
    assert len(resp.json()) == 1
    assert resp.json()[0]["id"] == run_id

    resp = client.get(f"/api/properties/{prop['public_id']}/positioning/runs/{run_id}")
    assert resp.status_code == 200
    assert resp.json()["id"] == run_id


def test_get_positioning_run_404_for_unknown_id():
    prop = seed_default_property()
    client = _make_client()

    resp = client.get(f"/api/properties/{prop['public_id']}/positioning/runs/999999")

    assert resp.status_code == 404


def test_get_positioning_run_404_when_not_visible_to_another_team():
    prop = _seed_property_with_icp()
    _, team = seed_default_team()
    run_id = service.create_positioning_run(trigger="cli", team_id=team["id"], property_id=prop["id"])
    client = _make_client()

    stranger = service.create_user_if_missing("stranger-positioning@example.com", "Stranger")
    service.create_team("Stranger Team", owner_user_id=stranger["id"])

    resp = client.get(
        f"/api/properties/{prop['public_id']}/positioning/runs/{run_id}",
        headers={"X-Open-Aeo-User-Id": str(stranger["id"])},
    )

    # The property itself isn't visible to the stranger, so _require_property 404s
    # before the run lookup even happens.
    assert resp.status_code == 404


def test_get_current_positioning_null_when_none_generated_yet():
    prop = seed_default_property()
    client = _make_client()

    resp = client.get(f"/api/properties/{prop['public_id']}/positioning")

    assert resp.status_code == 200
    assert resp.json() is None


def test_get_current_positioning_returns_generated_doc_with_is_stale():
    prop = _seed_property_with_icp()
    _, team = seed_default_team()
    run_id = service.create_positioning_run(trigger="cli", team_id=team["id"], property_id=prop["id"])
    mark = service.get_latest_change_log_id(prop["id"])
    service.create_positioning(
        source_run_id=run_id, value_proposition="We help teams do X.",
        differentiation_points=[{"point": "p", "evidence": "e"}],
        messaging_pillars=[{"pillar": "p", "description": "d", "evidence": "e"}],
        generated_at_change_log_id=mark,
    )
    client = _make_client()

    resp = client.get(f"/api/properties/{prop['public_id']}/positioning")

    assert resp.status_code == 200
    body = resp.json()
    assert body["value_proposition"] == "We help teams do X."
    assert body["is_stale"] is False


def test_get_current_positioning_reflects_staleness_through_real_api():
    prop = _seed_property_with_icp()
    _, team = seed_default_team()
    positioning_run_id = service.create_positioning_run(trigger="cli", team_id=team["id"], property_id=prop["id"])
    mark = service.get_latest_change_log_id(prop["id"])
    service.create_positioning(
        source_run_id=positioning_run_id, value_proposition="v1", differentiation_points=[], messaging_pillars=[],
        generated_at_change_log_id=mark,
    )

    # New Grounding Loop data written after generation -> should flip is_stale
    # through the real Pydantic response model, not just the raw service dict.
    research_run_id = service.create_research_run(
        trigger="cli", competitors=[], team_id=team["id"], property_id=prop["id"]
    )
    service.create_icp(source_run_id=research_run_id, segment_name="Seg2", description="d2", pain_points=[])

    client = _make_client()
    resp = client.get(f"/api/properties/{prop['public_id']}/positioning")

    assert resp.status_code == 200
    assert resp.json()["is_stale"] is True


def test_get_positioning_history():
    prop = _seed_property_with_icp()
    _, team = seed_default_team()
    run_id = service.create_positioning_run(trigger="cli", team_id=team["id"], property_id=prop["id"])
    mark = service.get_latest_change_log_id(prop["id"])
    service.create_positioning(
        source_run_id=run_id, value_proposition="v1", differentiation_points=[], messaging_pillars=[],
        generated_at_change_log_id=mark,
    )
    service.create_positioning(
        source_run_id=run_id, value_proposition="v2", differentiation_points=[], messaging_pillars=[],
        generated_at_change_log_id=mark,
    )
    client = _make_client()

    resp = client.get(f"/api/properties/{prop['public_id']}/positioning/history")

    assert resp.status_code == 200
    body = resp.json()
    assert len(body) == 2
    assert body[0]["value_proposition"] == "v2"  # newest first


def test_positioning_endpoints_404_for_unknown_property():
    client = _make_client()

    assert client.get("/api/properties/does-not-exist/positioning").status_code == 404
    assert client.get("/api/properties/does-not-exist/positioning/history").status_code == 404
    assert client.get("/api/properties/does-not-exist/positioning/runs").status_code == 404
