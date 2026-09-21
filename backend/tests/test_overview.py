from fastapi.testclient import TestClient

from tests.conftest import seed_default_property, seed_default_team
from open_aeo.core import service
from open_aeo.core.overview import _build_insight, _reshape_category_trend, build_property_overview


def _make_client():
    from open_aeo.main import app

    return TestClient(app)


# --- _build_insight (pure function) ---------------------------------------------


def test_build_insight_picks_best_and_worst():
    trend = {
        "structured_semantics": {"name": "Structured Semantics", "weight": 13, "scores": [80.0, 92.0]},
        "freshness": {"name": "Freshness", "weight": 4, "scores": [60.0, 45.0]},
    }
    insight = _build_insight(trend)

    assert insight is not None
    assert "Structured Semantics" in insight["message"]
    assert "Freshness" in insight["message"]
    assert insight["focus_category_id"] == "freshness"
    assert insight["focus_category_name"] == "Freshness"


def test_build_insight_handles_single_category_with_data():
    trend = {
        "crawlability": {"name": "Crawlability", "weight": 10, "scores": [70.0]},
        "freshness": {"name": "Freshness", "weight": 4, "scores": []},  # not yet measured
    }
    insight = _build_insight(trend)

    assert insight is not None
    assert insight["focus_category_id"] == "crawlability"
    assert "only category with real data" in insight["message"]


def test_build_insight_handles_no_data():
    assert _build_insight({}) is None
    assert _build_insight({"freshness": {"name": "Freshness", "weight": 4, "scores": []}}) is None


# --- _reshape_category_trend -----------------------------------------------------


def test_reshape_category_trend_orders_oldest_to_newest():
    # list_audit_runs returns newest-first; the reshape must flip that for a
    # left-to-right-chronological sparkline.
    newest_first_runs = [
        {"category_scores": [{"id": "crawlability", "name": "Crawlability", "weight": 10, "score": 90.0, "verdict": "pass_excellent"}]},
        {"category_scores": [{"id": "crawlability", "name": "Crawlability", "weight": 10, "score": 70.0, "verdict": "pass_good"}]},
    ]
    trend = _reshape_category_trend(newest_first_runs)

    assert trend["crawlability"]["scores"] == [70.0, 90.0]
    assert trend["crawlability"]["name"] == "Crawlability"


# --- build_property_overview ------------------------------------------------------


def _seed_overview_fixture():
    prop = seed_default_property()
    _, team = seed_default_team()

    for score in (40.0, 65.0):
        service.record_audit_run(
            company_name="Acme Inc", company_domain="acme.com", competitors=[], mode="quick",
            overall_score=score, overall_verdict="warning",
            category_scores=[
                {"id": "structured_semantics", "name": "Structured Semantics", "score": score, "verdict": "warning", "weight": 13},
            ],
            team_id=team["id"], property_id=prop["id"],
        )

    run_id = service.create_agent_run(
        trigger="cli", company_name="Acme Inc", company_domain="acme.com", competitors=[],
        question_count=1, team_id=team["id"], property_id=prop["id"],
    )
    for priority, title in [("critical", "Fix robots.txt"), ("high", "Add schema"), ("high", "Improve FAQ")]:
        service.create_recommendation(
            run_id=run_id, company_domain="acme.com", surface="content", signal_type="discoverability",
            title=title, description="d", rationale="r", priority=priority,
        )
    return prop


def test_build_property_overview_shape():
    prop = _seed_overview_fixture()
    user, _ = seed_default_team()

    overview = build_property_overview(prop["public_id"], user["id"])

    assert overview is not None
    assert overview["property"]["company_domain"] == "acme.com"
    assert overview["latest_audit"]["overall_score"] == 65.0  # most recently recorded
    assert overview["category_trend"]["structured_semantics"]["scores"] == [40.0, 65.0]
    assert overview["needs_attention"]["critical"]["count"] == 1
    assert overview["needs_attention"]["high"]["count"] == 2
    assert overview["needs_attention"]["low"]["count"] == 0
    assert len(overview["needs_attention"]["high"]["preview"]) == 2
    assert len(overview["recent_runs"]) >= 1
    assert overview["insight"]["focus_category_id"] == "structured_semantics"
    # _seed_overview_fixture records 2 AuditRuns (40.0 -> 65.0), so drift is
    # populated — the fixture's category-score jump (25 points) clears the
    # threshold.
    assert overview["drift"] is not None
    assert overview["drift"]["category_deltas"] == [
        {
            "category_id": "structured_semantics",
            "name": "Structured Semantics",
            "previous_score": 40.0,
            "current_score": 65.0,
            "delta": 25.0,
        }
    ]
    assert overview["drift"]["citation_changes"] == []


def test_build_property_overview_404_when_not_visible():
    prop = _seed_overview_fixture()
    stranger = service.create_user_if_missing("stranger-overview@example.com", "Stranger")
    service.create_team("Stranger Team", owner_user_id=stranger["id"])

    assert build_property_overview(prop["public_id"], stranger["id"]) is None


def test_build_property_overview_handles_empty_property():
    owner, team = seed_default_team()
    prop = service.get_or_create_property(team["id"], "Bare Co", "bare.co", actor_user_id=owner["id"])

    overview = build_property_overview(prop["public_id"], owner["id"])

    assert overview["latest_audit"] is None
    assert overview["category_trend"] == {}
    assert overview["insight"] is None
    assert overview["needs_attention"]["critical"]["count"] == 0
    assert overview["recent_runs"] == []
    assert overview["drift"] is None


def test_build_property_overview_drift_is_none_with_only_one_audit_run():
    owner, team = seed_default_team()
    prop = service.get_or_create_property(team["id"], "One Run Co", "onerun.co", actor_user_id=owner["id"])
    service.record_audit_run(
        company_name="One Run Co", company_domain="onerun.co", competitors=[], mode="quick",
        overall_score=50.0, overall_verdict="warning", category_scores=[],
        team_id=team["id"], property_id=prop["id"],
    )

    overview = build_property_overview(prop["public_id"], owner["id"])

    assert overview["drift"] is None


# --- API endpoint ------------------------------------------------------------------


def test_property_overview_endpoint_shape_and_validation():
    prop = _seed_overview_fixture()
    client = _make_client()

    resp = client.get(f"/api/properties/{prop['public_id']}/overview")

    assert resp.status_code == 200
    body = resp.json()
    assert body["property"]["company_domain"] == "acme.com"
    assert body["latest_audit"]["overall_score"] == 65.0
    assert body["category_trend"]["structured_semantics"]["scores"] == [40.0, 65.0]
    assert body["needs_attention"]["critical"]["count"] == 1
    assert body["insight"]["focus_category_id"] == "structured_semantics"
    assert body["drift"]["category_deltas"][0]["delta"] == 25.0


def test_property_overview_endpoint_404_when_not_visible():
    prop = _seed_overview_fixture()
    stranger = service.create_user_if_missing("stranger-overview-api@example.com", "Stranger")
    service.create_team("Stranger Team API", owner_user_id=stranger["id"])

    client = _make_client()
    resp = client.get(f"/api/properties/{prop['public_id']}/overview", headers={"X-Open-Aeo-User-Id": str(stranger["id"])})
    assert resp.status_code == 404
