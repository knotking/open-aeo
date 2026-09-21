from unittest.mock import patch

from fastapi.testclient import TestClient

from open_aeo.audit.engines.base import CheckResult
from open_aeo.core import service


def _make_client():
    from open_aeo.main import app

    return TestClient(app)


def test_list_modes():
    client = _make_client()
    resp = client.get("/api/audits/modes")
    assert resp.status_code == 200
    mode_ids = {m["id"] for m in resp.json()}
    assert mode_ids == {"quick", "fast", "standard", "deep"}


def test_list_categories():
    client = _make_client()
    resp = client.get("/api/audits/categories")
    assert resp.status_code == 200
    categories = resp.json()
    assert len(categories) == 12
    assert sum(c["weight"] for c in categories) == 100


def test_run_audit_rejects_unknown_mode():
    client = _make_client()
    resp = client.post(
        "/api/audits",
        json={"company_name": "Acme", "company_domain": "acme.com", "mode": "not_a_real_mode"},
    )
    assert resp.status_code == 400


def test_run_audit_returns_scored_result():
    # Mock execute_audit itself — this test is about the API contract (request
    # shape, response shape, that scoring/recommendations wire together correctly),
    # not about re-testing the engines, which already have their own coverage.
    fake_results = {
        "organization_schema": CheckResult(check_id="organization_schema", raw_value=1.0, evidence={}),
        "robots_txt_validity": CheckResult(check_id="robots_txt_validity", raw_value=False, evidence={}),
    }

    with patch("open_aeo.audit.orchestrator.executor.execute_audit", return_value=fake_results):
        client = _make_client()
        resp = client.post(
            "/api/audits",
            json={
                "company_name": "Acme",
                "company_domain": "acme.com",
                "competitors": ["CompetitorA"],
                "mode": "quick",
            },
        )

    assert resp.status_code == 200
    body = resp.json()
    assert body["company_domain"] == "acme.com"
    assert body["mode"] == "quick"
    assert 0 <= body["overall_score"] <= 100
    assert body["overall_verdict"] in {"pass_excellent", "pass_good", "warning", "fail", "critical"}
    assert len(body["categories"]) == 12

    structured_semantics = next(c for c in body["categories"] if c["category_id"] == "structured_semantics")
    org_check = next(c for c in structured_semantics["check_results"] if c["check_id"] == "organization_schema")
    assert org_check["score"] == 100.0

    # robots_txt_validity failed and is critical_gate — should produce a recommendation.
    rec_ids = {r["check_id"] for r in body["recommendations"]}
    assert "robots_txt_validity" in rec_ids


def test_run_audit_persists_to_history():
    fake_results = {
        "organization_schema": CheckResult(check_id="organization_schema", raw_value=1.0, evidence={}),
    }

    with patch("open_aeo.audit.orchestrator.executor.execute_audit", return_value=fake_results):
        client = _make_client()
        post_resp = client.post(
            "/api/audits",
            json={"company_name": "Acme", "company_domain": "acme.com", "mode": "quick"},
        )
        history_resp = client.get("/api/audits/history")

    assert post_resp.status_code == 200
    assert history_resp.status_code == 200
    history = history_resp.json()
    assert len(history) == 1
    assert history[0]["company_domain"] == "acme.com"
    assert history[0]["mode"] == "quick"
    assert history[0]["overall_score"] == post_resp.json()["overall_score"]
    assert history[0]["overall_verdict"] == post_resp.json()["overall_verdict"]
    # history is intentionally lightweight — no category/check detail
    assert "categories" not in history[0]


def test_audit_history_respects_limit():
    fake_results = {"organization_schema": CheckResult(check_id="organization_schema", raw_value=1.0, evidence={})}
    client = _make_client()
    with patch("open_aeo.audit.orchestrator.executor.execute_audit", return_value=fake_results):
        for _ in range(3):
            client.post("/api/audits", json={"company_name": "Acme", "company_domain": "acme.com", "mode": "quick"})

    resp = client.get("/api/audits/history", params={"limit": 2})
    assert resp.status_code == 200
    assert len(resp.json()) == 2


def test_get_audit_run_returns_full_detail():
    fake_results = {
        "organization_schema": CheckResult(check_id="organization_schema", raw_value=1.0, evidence={}),
        "robots_txt_validity": CheckResult(check_id="robots_txt_validity", raw_value=False, evidence={}),
    }
    with patch("open_aeo.audit.orchestrator.executor.execute_audit", return_value=fake_results):
        client = _make_client()
        client.post("/api/audits", json={"company_name": "Acme", "company_domain": "acme.com", "mode": "quick"})
        run_id = client.get("/api/audits/history").json()[0]["id"]

        resp = client.get(f"/api/audits/{run_id}")

    assert resp.status_code == 200
    body = resp.json()
    assert body["company_domain"] == "acme.com"
    assert len(body["check_results"]) == 2
    assert any(c["check_id"] == "organization_schema" for c in body["check_results"])
    assert len(body["recommendations"]) >= 1  # robots_txt_validity failed -> a recommendation


def test_get_audit_run_404_for_unknown_id():
    client = _make_client()
    resp = client.get("/api/audits/999999")
    assert resp.status_code == 404


def test_audit_run_report_html_and_json():
    fake_results = {"organization_schema": CheckResult(check_id="organization_schema", raw_value=1.0, evidence={})}
    with patch("open_aeo.audit.orchestrator.executor.execute_audit", return_value=fake_results):
        client = _make_client()
        client.post("/api/audits", json={"company_name": "Acme", "company_domain": "acme.com", "mode": "quick"})
        run_id = client.get("/api/audits/history").json()[0]["id"]

        html_resp = client.get(f"/api/audits/{run_id}/report")
        json_resp = client.get(f"/api/audits/{run_id}/report", params={"format": "json"})

    assert html_resp.status_code == 200
    assert "text/html" in html_resp.headers["content-type"]
    assert "acme.com" in html_resp.text

    assert json_resp.status_code == 200
    assert json_resp.headers["content-type"].startswith("application/json")
    assert json_resp.json()["company_domain"] == "acme.com"


def test_audit_run_report_level_simple_trims_json_and_html():
    fake_results = {"organization_schema": CheckResult(check_id="organization_schema", raw_value=1.0, evidence={})}
    with patch("open_aeo.audit.orchestrator.executor.execute_audit", return_value=fake_results):
        client = _make_client()
        client.post("/api/audits", json={"company_name": "Acme", "company_domain": "acme.com", "mode": "quick"})
        run_id = client.get("/api/audits/history").json()[0]["id"]

        json_resp = client.get(f"/api/audits/{run_id}/report", params={"format": "json", "level": "simple"})
        html_resp = client.get(f"/api/audits/{run_id}/report", params={"level": "simple"})

    assert json_resp.status_code == 200
    body = json_resp.json()
    assert "categories" not in body
    assert "visited_urls" not in body
    assert "citation_findings" not in body
    assert body["company_domain"] == "acme.com"

    assert "<h2>Detailed data</h2>" not in html_resp.text


def test_audit_run_report_404_when_not_visible_to_another_team():
    fake_results = {"organization_schema": CheckResult(check_id="organization_schema", raw_value=1.0, evidence={})}
    with patch("open_aeo.audit.orchestrator.executor.execute_audit", return_value=fake_results):
        client = _make_client()
        client.post("/api/audits", json={"company_name": "Acme", "company_domain": "acme.com", "mode": "quick"})
        run_id = client.get("/api/audits/history").json()[0]["id"]

    stranger = service.create_user_if_missing("stranger-audit@example.com", "Stranger")
    service.create_team("Stranger Team", owner_user_id=stranger["id"])

    resp = client.get(f"/api/audits/{run_id}/report", headers={"X-Open-Aeo-User-Id": str(stranger["id"])})
    assert resp.status_code == 404
