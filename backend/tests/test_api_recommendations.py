from fastapi.testclient import TestClient

from tests.conftest import seed_default_property, seed_default_team
from open_aeo.core import service


def _make_client():
    # Imported lazily, after the isolated_db fixture has already patched the DB path,
    # so the app's startup hook initializes against the test database.
    from open_aeo.main import app

    return TestClient(app)


def _seed_one_recommendation():
    prop = seed_default_property()
    _, team = seed_default_team()
    run_id = service.create_agent_run(
        trigger="cli",
        company_name="Acme Inc",
        company_domain="acme.com",
        competitors=[],
        question_count=3,
        team_id=team["id"],
        property_id=prop["id"],
    )
    return service.create_recommendation(
        run_id=run_id,
        company_domain="acme.com",
        surface="content",
        signal_type="citation_rate",
        title="Publish comparison content",
        description="desc",
        rationale="rationale",
        priority="high",
    )


def test_list_and_get_recommendation():
    rec_id = _seed_one_recommendation()
    client = _make_client()

    resp = client.get("/api/recommendations")
    assert resp.status_code == 200
    assert len(resp.json()) == 1

    resp = client.get(f"/api/recommendations/{rec_id}")
    assert resp.status_code == 200
    assert resp.json()["id"] == rec_id


def test_get_recommendation_404():
    client = _make_client()
    resp = client.get("/api/recommendations/999")
    assert resp.status_code == 404


def test_patch_recommendation_status_writes_event():
    rec_id = _seed_one_recommendation()
    client = _make_client()

    resp = client.patch(f"/api/recommendations/{rec_id}", json={"status": "approved"})
    assert resp.status_code == 200
    assert resp.json()["status"] == "approved"

    resp = client.get(f"/api/recommendations/{rec_id}/events")
    assert resp.status_code == 200
    events = resp.json()
    assert [e["event_type"] for e in events] == ["created", "status_changed"]


def test_patch_recommendation_invalid_status():
    rec_id = _seed_one_recommendation()
    client = _make_client()

    resp = client.patch(f"/api/recommendations/{rec_id}", json={"status": "bogus"})
    assert resp.status_code == 400


def test_filters():
    _seed_one_recommendation()
    client = _make_client()

    resp = client.get("/api/recommendations", params={"surface": "content"})
    assert len(resp.json()) == 1

    resp = client.get("/api/recommendations", params={"surface": "technical_seo"})
    assert len(resp.json()) == 0


def test_priority_filter():
    _seed_one_recommendation()
    client = _make_client()

    resp = client.get("/api/recommendations", params={"priority": "high"})
    assert len(resp.json()) == 1

    resp = client.get("/api/recommendations", params={"priority": "low"})
    assert len(resp.json()) == 0


def test_effort_filter_and_default():
    rec_id = _seed_one_recommendation()
    client = _make_client()

    resp = client.get(f"/api/recommendations/{rec_id}")
    assert resp.json()["estimated_effort"] == "M"  # default, since _seed_one_recommendation doesn't set it

    resp = client.get("/api/recommendations", params={"estimated_effort": "M"})
    assert len(resp.json()) == 1

    resp = client.get("/api/recommendations", params={"estimated_effort": "L"})
    assert len(resp.json()) == 0


def test_domain_filter_and_domains_endpoint():
    _seed_one_recommendation()
    client = _make_client()

    resp = client.get("/api/recommendations", params={"domain": "acme.com"})
    assert len(resp.json()) == 1

    resp = client.get("/api/recommendations", params={"domain": "other.com"})
    assert len(resp.json()) == 0

    resp = client.get("/api/recommendations/domains")
    assert resp.status_code == 200
    assert resp.json() == ["acme.com"]


def test_list_runs():
    _seed_one_recommendation()
    client = _make_client()

    resp = client.get("/api/runs")
    assert resp.status_code == 200
    assert len(resp.json()) == 1

    run_id = resp.json()[0]["id"]
    resp = client.get(f"/api/runs/{run_id}")
    assert resp.status_code == 200
    assert len(resp.json()["recommendations"]) == 1


def test_agent_run_report_html_and_json():
    _seed_one_recommendation()
    client = _make_client()
    run_id = client.get("/api/runs").json()[0]["id"]

    html_resp = client.get(f"/api/runs/{run_id}/report")
    json_resp = client.get(f"/api/runs/{run_id}/report", params={"format": "json"})

    assert html_resp.status_code == 200
    assert "text/html" in html_resp.headers["content-type"]
    assert "acme.com" in html_resp.text
    # No analyst_report yet — this run is still "running" (never completed by this
    # fixture), so the template shows the in-progress fallback rather than a
    # generated executive report.
    assert "still in progress" in html_resp.text

    assert json_resp.status_code == 200
    assert json_resp.json()["company_domain"] == "acme.com"


def test_agent_run_report_level_simple_trims_json_and_html():
    _seed_one_recommendation()
    client = _make_client()
    run_id = client.get("/api/runs").json()[0]["id"]

    json_resp = client.get(f"/api/runs/{run_id}/report", params={"format": "json", "level": "simple"})
    html_resp = client.get(f"/api/runs/{run_id}/report", params={"level": "simple"})
    deep_json_resp = client.get(f"/api/runs/{run_id}/report", params={"format": "json", "level": "deep"})

    assert json_resp.status_code == 200
    body = json_resp.json()
    assert "citation_findings" not in body
    assert "visited_urls" not in body
    assert "findings_by_engine" not in body
    assert body["company_domain"] == "acme.com"

    assert "<h2>Detailed data</h2>" not in html_resp.text

    # level=deep (and the default, per test_agent_run_report_html_and_json above)
    # still return everything.
    assert "citation_findings" in deep_json_resp.json()


def test_agent_run_report_404_when_not_visible_to_another_team():
    _seed_one_recommendation()
    client = _make_client()
    run_id = client.get("/api/runs").json()[0]["id"]

    stranger = service.create_user_if_missing("stranger-run@example.com", "Stranger")
    service.create_team("Stranger Team", owner_user_id=stranger["id"])

    resp = client.get(f"/api/runs/{run_id}/report", headers={"X-Open-Aeo-User-Id": str(stranger["id"])})
    assert resp.status_code == 404


def test_pipeline_stages_endpoint():
    client = _make_client()

    resp = client.get("/api/pipeline-stages")
    assert resp.status_code == 200
    stages = resp.json()
    assert [s["key"] for s in stages] == [
        "technical_scan_agent",
        "question_discovery_agent",
        "citation_check_agent",
        "reddit_query_agent",
        "reddit_search_agent",
        "reddit_mention_agent",
        "audit_scoring_agent",
        "recommendation_writer_agent",
        "audit_framework_checks",  # synthetic — the Audit Framework's own final stage
    ]
    assert all(s["label"] for s in stages)
