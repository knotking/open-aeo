from unittest.mock import patch

from fastapi.testclient import TestClient

from tests.conftest import promote_to_admin, seed_default_property, seed_default_team
from open_aeo.core import service


def _make_client():
    from open_aeo.main import app

    return TestClient(app)


_NO_METADATA = {"site_title": None, "site_description": None, "favicon_url": None}


def test_register_domain():
    client = _make_client()

    with patch("open_aeo.core.site_metadata.fetch_site_metadata", return_value=_NO_METADATA):
        resp = client.post("/api/domains", json={"company_name": "Acme Inc", "company_domain": "acme.com"})

    assert resp.status_code == 201
    body = resp.json()
    assert body["company_domain"] == "acme.com"
    assert body["company_name"] == "Acme Inc"
    assert "public_id" in body


def test_register_domain_is_idempotent_per_team():
    client = _make_client()

    with patch("open_aeo.core.site_metadata.fetch_site_metadata", return_value=_NO_METADATA):
        first = client.post("/api/domains", json={"company_name": "Acme Inc", "company_domain": "acme.com"})
        second = client.post("/api/domains", json={"company_name": "Acme Inc", "company_domain": "acme.com"})

    assert first.json()["public_id"] == second.json()["public_id"]


def test_trigger_scan_404_for_unregistered_domain():
    client = _make_client()

    resp = client.post("/api/domains/does-not-exist/scans", json={})

    assert resp.status_code == 404


def test_trigger_scan_enqueues_a_run():
    client = _make_client()

    with patch("open_aeo.core.site_metadata.fetch_site_metadata", return_value=_NO_METADATA):
        domain = client.post("/api/domains", json={"company_name": "Acme Inc", "company_domain": "acme.com"}).json()

    with patch("open_aeo.agent.run.run_aeo_audit") as mock_run:
        resp = client.post(f"/api/domains/{domain['public_id']}/scans", json={"question_count": 1})

    assert resp.status_code == 202
    body = resp.json()
    assert body["status"] == "running"
    assert body["company_domain"] == "acme.com"
    # The background thread may not have started yet by the time the response
    # returns (that's the point — trigger returns immediately) — just confirm the
    # run row exists and matches, not that run_aeo_audit necessarily ran already.
    run = service.get_agent_run(body["id"])
    assert run is not None
    assert run["company_domain"] == "acme.com"


def test_get_scan_status_404_for_unknown_run():
    client = _make_client()

    resp = client.get("/api/scans/999999")

    assert resp.status_code == 404


def test_get_scan_status_returns_current_state():
    prop = seed_default_property()
    _, team = seed_default_team()
    run_id = service.create_agent_run(
        trigger="api",
        company_name="Acme Inc",
        company_domain="acme.com",
        competitors=[],
        question_count=1,
        team_id=team["id"],
        property_id=prop["id"],
    )

    client = _make_client()
    resp = client.get(f"/api/scans/{run_id}")

    assert resp.status_code == 200
    assert resp.json()["id"] == run_id


def test_admin_reset_wipes_domains_and_scans():
    client = _make_client()

    with patch("open_aeo.core.site_metadata.fetch_site_metadata", return_value=_NO_METADATA):
        client.post("/api/domains", json={"company_name": "Acme Inc", "company_domain": "acme.com"})

    assert client.get("/api/properties").json() != []

    resp = client.post("/api/admin/reset")

    assert resp.status_code == 200
    assert resp.json() == {"reset": True}
    assert client.get("/api/properties").json() == []


def test_trigger_scan_records_triggered_by_user_id():
    client = _make_client()

    with patch("open_aeo.core.site_metadata.fetch_site_metadata", return_value=_NO_METADATA):
        domain = client.post("/api/domains", json={"company_name": "Acme Inc", "company_domain": "acme.com"}).json()

    with patch("open_aeo.agent.run.run_aeo_audit"):
        resp = client.post(f"/api/domains/{domain['public_id']}/scans", json={"question_count": 1})

    assert resp.json()["triggered_by_user_id"] is not None


def test_get_scan_usage_returns_recorded_calls():
    prop = seed_default_property()
    _, team = seed_default_team()
    run_id = service.create_agent_run(
        trigger="api", company_name="Acme Inc", company_domain="acme.com", competitors=[],
        question_count=1, team_id=team["id"], property_id=prop["id"],
    )
    service.record_llm_usage(
        run_id=run_id, provider="gemini", model="gemini-flash-latest", purpose="citation_check",
        input_tokens=1000, output_tokens=500,
    )

    client = _make_client()
    resp = client.get(f"/api/scans/{run_id}/usage")

    assert resp.status_code == 200
    body = resp.json()
    assert body["run_id"] == run_id
    assert len(body["usage"]) == 1
    assert body["total_input_tokens"] == 1000
    assert body["total_estimated_cost_usd"] > 0


def test_get_scan_usage_404_for_unknown_run():
    client = _make_client()

    resp = client.get("/api/scans/999999/usage")

    assert resp.status_code == 404


def test_get_llm_usage_admin_endpoint_aggregates():
    prop = seed_default_property()
    admin, team = seed_default_team()
    run_id = service.create_agent_run(
        trigger="api", company_name="Acme Inc", company_domain="acme.com", competitors=[],
        question_count=1, team_id=team["id"], property_id=prop["id"],
    )
    service.record_llm_usage(
        run_id=run_id, provider="gemini", model="gemini-flash-latest", purpose="citation_check",
        input_tokens=1000, output_tokens=500,
    )
    # seed_default_team()'s user defaults to role="member" (see conftest.py) —
    # this endpoint is admin-only now, so promote explicitly rather than
    # relying on the headerless-bootstrap-happens-to-be-admin ordering
    # accident test_admin_reset_wipes_domains_and_scans below leans on.
    promote_to_admin(admin["id"])

    client = _make_client()
    resp = client.get("/api/admin/llm-usage", headers={"X-Open-Aeo-User-Id": str(admin["id"])})

    assert resp.status_code == 200
    body = resp.json()
    assert body["total_calls"] == 1
    assert body["by_purpose"]["citation_check"]["calls"] == 1
    assert body["by_provider"]["gemini"]["calls"] == 1


def test_get_llm_usage_403_for_non_admin_member():
    seed_default_property()
    member, _ = seed_default_team()  # defaults to role="member"

    client = _make_client()
    resp = client.get("/api/admin/llm-usage", headers={"X-Open-Aeo-User-Id": str(member["id"])})

    assert resp.status_code == 403


def test_create_scan_share_link_is_idempotent():
    prop = seed_default_property()
    _, team = seed_default_team()
    run_id = service.create_agent_run(
        trigger="api", company_name="Acme Inc", company_domain="acme.com", competitors=[],
        question_count=1, team_id=team["id"], property_id=prop["id"],
    )
    client = _make_client()

    first = client.post(f"/api/scans/{run_id}/share")
    second = client.post(f"/api/scans/{run_id}/share")
    assert first.status_code == 200
    token = first.json()["token"]
    assert second.json()["token"] == token  # idempotent, doesn't rotate an already-shared link
    assert first.json()["url"].endswith(f"/api/public/reports/{token}")

    html_resp = client.get(f"/api/public/reports/{token}")
    assert html_resp.status_code == 200
    assert "acme.com" in html_resp.text

    json_resp = client.get(f"/api/public/reports/{token}", params={"format": "json"})
    assert json_resp.status_code == 200
    assert json_resp.json()["company_domain"] == "acme.com"


def test_public_report_bypasses_require_api_key_entirely():
    """The actual point of this route: it must stay reachable with zero auth
    even once OPEN_AEO_REQUIRE_API_KEY=true locks down everything else (see
    test_api_auth.py's test_require_api_key_blocks_headerless_requests for
    the same pattern applied to a normal endpoint)."""
    prop = seed_default_property()
    _, team = seed_default_team()
    run_id = service.create_agent_run(
        trigger="api", company_name="Acme Inc", company_domain="acme.com", competitors=[],
        question_count=1, team_id=team["id"], property_id=prop["id"],
    )
    client = _make_client()
    token = client.post(f"/api/scans/{run_id}/share").json()["token"]

    with patch("open_aeo.core.identity.REQUIRE_API_KEY", True):
        # A normal endpoint with no key now 401s...
        blocked = client.get(f"/api/scans/{run_id}")
        assert blocked.status_code == 401
        # ...but the public report route, with no key either, still works.
        public_resp = client.get(f"/api/public/reports/{token}")
        assert public_resp.status_code == 200
        assert "acme.com" in public_resp.text


def test_create_scan_share_link_404_for_unregistered_scan():
    client = _make_client()

    resp = client.post("/api/scans/999999/share")

    assert resp.status_code == 404


def test_create_scan_share_link_404_when_not_visible_to_another_team():
    prop = seed_default_property()
    _, team = seed_default_team()
    run_id = service.create_agent_run(
        trigger="api", company_name="Acme Inc", company_domain="acme.com", competitors=[],
        question_count=1, team_id=team["id"], property_id=prop["id"],
    )
    stranger = service.create_user_if_missing("stranger-share@example.com", "Stranger")
    service.create_team("Stranger Team", owner_user_id=stranger["id"])

    client = _make_client()
    resp = client.post(f"/api/scans/{run_id}/share", headers={"X-Open-Aeo-User-Id": str(stranger["id"])})

    assert resp.status_code == 404


def test_revoke_scan_share_link_invalidates_the_public_url():
    prop = seed_default_property()
    _, team = seed_default_team()
    run_id = service.create_agent_run(
        trigger="api", company_name="Acme Inc", company_domain="acme.com", competitors=[],
        question_count=1, team_id=team["id"], property_id=prop["id"],
    )
    client = _make_client()
    token = client.post(f"/api/scans/{run_id}/share").json()["token"]

    revoke_resp = client.delete(f"/api/scans/{run_id}/share")
    assert revoke_resp.status_code == 204

    public_resp = client.get(f"/api/public/reports/{token}")
    assert public_resp.status_code == 404


def test_public_report_404_for_unknown_token():
    client = _make_client()

    resp = client.get("/api/public/reports/does-not-exist")

    assert resp.status_code == 404
