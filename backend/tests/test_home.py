from fastapi.testclient import TestClient

from tests.conftest import seed_default_team
from open_aeo.core import service
from open_aeo.core.home import _build_home_insight, build_home_overview


def _make_client():
    from open_aeo.main import app

    return TestClient(app)


# --- _build_home_insight (pure function) ------------------------------------------


def test_build_home_insight_no_properties():
    assert _build_home_insight([], {}, 0, 0) is None


def test_build_home_insight_no_audits_yet():
    properties = [{"id": 1, "public_id": "p1", "company_domain": "acme.com"}]
    insight = _build_home_insight(properties, {}, 0, 0)

    assert insight is not None
    assert "No audits yet" in insight["message"]
    assert insight["focus_property_public_id"] is None


def test_build_home_insight_picks_worst_and_reports_urgency():
    properties = [
        {"id": 1, "public_id": "p1", "company_domain": "acme.com"},
        {"id": 2, "public_id": "p2", "company_domain": "beta.example.com"},
    ]
    latest_by_property = {1: {"overall_score": 80.0}, 2: {"overall_score": 20.0}}

    insight = _build_home_insight(properties, latest_by_property, critical_count=1, high_count=1)

    assert insight is not None
    assert "beta.example.com" in insight["message"]
    assert "20/100" in insight["message"]
    assert "1 critical" in insight["message"]
    assert insight["focus_property_public_id"] == "p2"
    assert insight["focus_property_domain"] == "beta.example.com"


def test_build_home_insight_no_urgent_items():
    properties = [{"id": 1, "public_id": "p1", "company_domain": "acme.com"}]
    latest_by_property = {1: {"overall_score": 95.0}}

    insight = _build_home_insight(properties, latest_by_property, critical_count=0, high_count=0)

    assert "no critical or high-priority items are open" in insight["message"]


# --- build_home_overview -----------------------------------------------------------


def _seed_home_fixture():
    owner, team = seed_default_team()
    acme = service.get_or_create_property(
        team_id=team["id"], company_name="Acme Inc", company_domain="acme.com", actor_user_id=owner["id"]
    )
    beta = service.get_or_create_property(
        team_id=team["id"], company_name="Beta Co", company_domain="beta.example.com", actor_user_id=owner["id"]
    )

    service.record_audit_run(
        company_name="Acme Inc", company_domain="acme.com", competitors=[], mode="quick",
        overall_score=80.0, overall_verdict="pass_good",
        category_scores=[{"id": "crawlability", "name": "Crawlability", "score": 80.0, "verdict": "pass_good", "weight": 10}],
        team_id=team["id"], property_id=acme["id"],
    )
    service.record_audit_run(
        company_name="Beta Co", company_domain="beta.example.com", competitors=[], mode="quick",
        overall_score=20.0, overall_verdict="critical",
        category_scores=[{"id": "crawlability", "name": "Crawlability", "score": 20.0, "verdict": "critical", "weight": 10}],
        team_id=team["id"], property_id=beta["id"],
    )

    acme_run = service.create_agent_run(
        trigger="cli", company_name="Acme Inc", company_domain="acme.com", competitors=[],
        question_count=1, team_id=team["id"], property_id=acme["id"],
    )
    beta_run = service.create_agent_run(
        trigger="cli", company_name="Beta Co", company_domain="beta.example.com", competitors=[],
        question_count=1, team_id=team["id"], property_id=beta["id"],
    )

    service.create_recommendation(
        run_id=acme_run, company_domain="acme.com", surface="content", signal_type="discoverability",
        title="Acme rec", description="d", rationale="r", priority="medium",
    )
    service.create_recommendation(
        run_id=beta_run, company_domain="beta.example.com", surface="technical_seo", signal_type="discoverability",
        title="Fix beta robots.txt", description="d", rationale="r", priority="critical",
    )
    service.create_recommendation(
        run_id=beta_run, company_domain="beta.example.com", surface="technical_seo", signal_type="discoverability",
        title="Add beta schema", description="d", rationale="r", priority="high",
    )

    return owner, team, acme, beta


def test_build_home_overview_aggregates_across_properties():
    owner, _, acme, beta = _seed_home_fixture()

    overview = build_home_overview(owner["id"])

    assert overview["property_count"] == 2
    assert overview["average_score"] == 50.0
    assert overview["average_verdict"] == "warning"
    assert overview["verdict_distribution"]["pass_good"] == 1
    assert overview["verdict_distribution"]["critical"] == 1
    assert overview["verdict_distribution"]["not_yet_audited"] == 0

    by_domain = {p["company_domain"]: p for p in overview["properties"]}
    assert by_domain["acme.com"]["latest_score"] == 80.0
    assert by_domain["beta.example.com"]["latest_verdict"] == "critical"

    assert overview["needs_attention"]["critical"]["count"] == 1
    assert overview["needs_attention"]["critical"]["preview"][0]["company_domain"] == "beta.example.com"
    assert overview["needs_attention"]["high"]["count"] == 1
    assert overview["needs_attention"]["medium"]["count"] == 1

    assert len(overview["recent_activity"]) == 4
    domains_in_activity = {e["company_domain"] for e in overview["recent_activity"]}
    assert domains_in_activity == {"acme.com", "beta.example.com"}
    timestamps = [e["timestamp"] for e in overview["recent_activity"]]
    assert timestamps == sorted(timestamps, reverse=True)

    assert overview["insight"]["focus_property_domain"] == "beta.example.com"


def test_build_home_overview_empty_for_user_with_no_properties():
    owner, _ = seed_default_team()

    overview = build_home_overview(owner["id"])

    assert overview["property_count"] == 0
    assert overview["average_score"] is None
    assert overview["average_verdict"] is None
    assert overview["properties"] == []
    assert overview["recent_activity"] == []
    assert overview["insight"] is None
    assert overview["needs_attention"]["critical"]["count"] == 0


# --- API endpoint --------------------------------------------------------------------


def test_home_endpoint_shape_and_validation():
    _seed_home_fixture()
    client = _make_client()

    resp = client.get("/api/home")

    assert resp.status_code == 200
    body = resp.json()
    assert body["property_count"] == 2
    assert body["average_score"] == 50.0
    assert body["verdict_distribution"]["critical"] == 1
    assert body["needs_attention"]["critical"]["count"] == 1
    assert body["insight"]["focus_property_domain"] == "beta.example.com"
    assert len(body["recent_activity"]) == 4
