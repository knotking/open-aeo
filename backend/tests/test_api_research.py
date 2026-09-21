from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from tests.conftest import seed_default_property, seed_default_team
from open_aeo.core import service


def _make_client():
    # Imported lazily, after the isolated_db fixture has already patched the DB path,
    # so the app's startup hook initializes against the test database.
    from open_aeo.main import app

    return TestClient(app)


def _seed_research_run(competitors=None):
    prop = seed_default_property()
    _, team = seed_default_team()
    run_id = service.create_research_run(
        trigger="cli", competitors=competitors or ["CompetitorA"], team_id=team["id"], property_id=prop["id"]
    )
    return prop, run_id


def test_trigger_research_run_returns_202_and_created_run():
    prop = seed_default_property()
    client = _make_client()

    # Patches the deferred import target in api/research.py so the background
    # thread's work is a no-op — same trick this codebase would need for any
    # POST-trigger-with-background-thread endpoint (no existing precedent for
    # api/runs.py's equivalent POST, so this establishes the pattern here).
    with patch("open_aeo.agent.research_run.run_research_pipeline", new=MagicMock()):
        resp = client.post(f"/api/properties/{prop['public_id']}/research", json={"competitors": ["CompetitorA"]})

    assert resp.status_code == 202
    body = resp.json()
    assert body["status"] == "running"
    assert body["competitors"] == ["CompetitorA"]
    assert body["property_id"] == prop["id"]


def test_trigger_research_run_404_for_unknown_property():
    client = _make_client()

    resp = client.post("/api/properties/does-not-exist/research", json={"competitors": []})

    assert resp.status_code == 404


def test_list_and_get_research_run():
    prop, run_id = _seed_research_run()
    client = _make_client()

    resp = client.get(f"/api/properties/{prop['public_id']}/research/runs")
    assert resp.status_code == 200
    assert len(resp.json()) == 1
    assert resp.json()[0]["id"] == run_id

    resp = client.get(f"/api/properties/{prop['public_id']}/research/runs/{run_id}")
    assert resp.status_code == 200
    assert resp.json()["id"] == run_id


def test_get_research_run_404_for_unknown_id():
    prop, _ = _seed_research_run()
    client = _make_client()

    resp = client.get(f"/api/properties/{prop['public_id']}/research/runs/999999")

    assert resp.status_code == 404


def test_get_research_run_404_when_not_visible_to_another_team():
    prop, run_id = _seed_research_run()
    client = _make_client()

    stranger = service.create_user_if_missing("stranger-research@example.com", "Stranger")
    service.create_team("Stranger Team", owner_user_id=stranger["id"])

    resp = client.get(
        f"/api/properties/{prop['public_id']}/research/runs/{run_id}",
        headers={"X-Open-Aeo-User-Id": str(stranger["id"])},
    )

    # The property itself isn't visible to the stranger, so _require_property 404s
    # before the run lookup even happens.
    assert resp.status_code == 404


def test_get_audience_returns_icps_with_nested_personas():
    prop, run_id = _seed_research_run()
    client = _make_client()

    icp_id = service.create_icp(
        source_run_id=run_id, segment_name="Growth-stage B2B SaaS", description="desc", pain_points=["gap"],
    )
    service.create_persona(
        icp_id=icp_id, name="VP Marketing", role_title="VP Marketing", goals=["grow pipeline"],
        pain_points=["no visibility"], source_run_id=run_id,
    )

    resp = client.get(f"/api/properties/{prop['public_id']}/research/audience")

    assert resp.status_code == 200
    body = resp.json()
    assert len(body) == 1
    assert body[0]["id"] == icp_id
    assert len(body[0]["personas"]) == 1
    assert body[0]["personas"][0]["role_title"] == "VP Marketing"


def test_get_audience_empty_list_when_no_research_run_yet():
    prop = seed_default_property()
    client = _make_client()

    resp = client.get(f"/api/properties/{prop['public_id']}/research/audience")

    assert resp.status_code == 200
    assert resp.json() == []


def test_get_competitive_signals():
    prop, run_id = _seed_research_run()
    client = _make_client()

    signal_id = service.create_competitive_signal(
        source_run_id=run_id, competitor_name="CompetitorA", signal_type="self_positioning", summary="positions as X",
    )

    resp = client.get(f"/api/properties/{prop['public_id']}/research/competitive-signals")

    assert resp.status_code == 200
    body = resp.json()
    assert len(body) == 1
    assert body[0]["id"] == signal_id
    assert body[0]["competitor_name"] == "CompetitorA"


def test_get_voice_of_customer_null_when_no_summary_yet():
    prop = seed_default_property()
    client = _make_client()

    resp = client.get(f"/api/properties/{prop['public_id']}/research/voice-of-customer")

    assert resp.status_code == 200
    assert resp.json() is None


def test_get_voice_of_customer_returns_latest_summary():
    prop, run_id = _seed_research_run()
    client = _make_client()

    service.create_voc_summary(
        source_run_id=run_id, mention_count=2,
        sentiment_breakdown={"positive": 1, "neutral": 1, "negative": 0},
        top_alternatives=[{"name": "Alt1", "count": 1}], recurring_themes=["theme"],
    )

    resp = client.get(f"/api/properties/{prop['public_id']}/research/voice-of-customer")

    assert resp.status_code == 200
    body = resp.json()
    assert body["mention_count"] == 2
    assert body["recurring_themes"] == ["theme"]


def test_research_endpoints_404_for_unknown_property():
    client = _make_client()

    assert client.get("/api/properties/does-not-exist/research/runs").status_code == 404
    assert client.get("/api/properties/does-not-exist/research/audience").status_code == 404
    assert client.get("/api/properties/does-not-exist/research/competitive-signals").status_code == 404
    assert client.get("/api/properties/does-not-exist/research/voice-of-customer").status_code == 404
