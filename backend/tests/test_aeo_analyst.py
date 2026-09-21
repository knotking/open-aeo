from unittest.mock import MagicMock, patch

from tests.conftest import seed_default_property, seed_default_team
from open_aeo.agent.tools import aeo_analyst
from open_aeo.agent.tools.aeo_analyst import AeoAnalystReport, generate_analyst_report
from open_aeo.core import service


def _make_linked_run(company_domain="acme.com"):
    """A completed AgentRun with a real finding and a linked AuditRun — the full
    shape generate_analyst_report's evidence payload is built from."""
    prop = seed_default_property(company_domain, "Acme Inc")
    _, team = seed_default_team()
    run_id = service.create_agent_run(
        trigger="cli", company_name="Acme Inc", company_domain=company_domain, competitors=["CompetitorA"],
        question_count=1, team_id=team["id"], property_id=prop["id"],
    )
    service.record_audit_finding(
        run_id=run_id, question="What's the best tool for X?", engine="gemini",
        brand_mentioned=True, brand_cited=True, competitor_mentioned=["CompetitorA"],
        raw_excerpt="Acme is a great choice.", signal_type="discoverability",
    )
    service.complete_agent_run(run_id, status="completed", summary={"discoverability": 1.0, "total_findings": 1})

    audit_run_id = service.record_audit_run(
        company_name="Acme Inc", company_domain=company_domain, competitors=[], mode="quick",
        overall_score=42.0, overall_verdict="fail",
        category_scores=[
            {"id": "structured_semantics", "name": "Structured Semantics", "score": 42.0, "verdict": "fail", "weight": 13}
        ],
        check_results=[
            {"check_id": "organization_schema", "raw_value": 0, "score": 0.0, "skipped": False, "skip_reason": None}
        ],
        recommendations=[],
        team_id=team["id"], property_id=prop["id"],
    )
    service.link_audit_run_to_agent_run(run_id, audit_run_id)
    return run_id


_FAKE_REPORT = AeoAnalystReport(
    overall_score=55,
    retrieval={"score": 60, "explanation": "Mostly crawlable."},
    intent_coverage={"score": 50, "explanation": "Some gaps."},
    evidence_strength={"score": 55, "explanation": "A few citations."},
    content_integrity={"score": 70, "explanation": "Consistent facts."},
    freshness={"score": 40, "explanation": "Stale pricing page."},
    ai_visibility={
        "brand_visibility_pct": 30, "citation_rate_pct": 20, "citation_share_pct": 25,
        "competitor_benchmark_name": "CompetitorA", "competitor_benchmark_score": 60,
        "whats_happening": "Acme trails CompetitorA on citations.",
    },
    biggest_gaps=[{"title": f"Gap {i}", "why_it_matters": "x", "evidence": "y"} for i in range(5)],
    top_opportunities=[
        {"rank": i, "action": f"Action {i}", "impact": "High", "effort": "Low", "why": "x", "do_this": "y"}
        for i in range(1, 6)
    ],
    losing_questions=[
        {"question": f"Q{i}", "who_wins_today": "CompetitorA", "why": "cited"} for i in range(8)
    ],
    thirty_day_plan={"fix": "fix it", "create": "create it", "build": "build it"},
)


def _fake_response(parsed=None, text=None):
    resp = MagicMock()
    resp.parsed = parsed
    resp.text = text
    return resp


def test_generate_analyst_report_none_without_api_key():
    run_id = _make_linked_run()
    with patch.object(aeo_analyst, "GOOGLE_API_KEY", ""):
        assert generate_analyst_report(run_id) is None


def test_generate_analyst_report_none_when_run_not_found():
    with patch.object(aeo_analyst, "GOOGLE_API_KEY", "fake-key"):
        assert generate_analyst_report(999999) is None


def test_generate_analyst_report_parses_and_truncates_lists():
    run_id = _make_linked_run()
    with (
        patch.object(aeo_analyst, "GOOGLE_API_KEY", "fake-key"),
        patch("open_aeo.gemini_client.get_gemini_client") as mock_get_client,
    ):
        mock_client = MagicMock()
        mock_client.models.generate_content.return_value = _fake_response(parsed=_FAKE_REPORT)
        mock_get_client.return_value = mock_client

        report = generate_analyst_report(run_id)

    assert report["overall_score"] == 55
    # Belt-and-suspenders truncation — the schema asks for exactly 3/3/up-to-5,
    # but a model's JSON mode doesn't reliably enforce list-length constraints.
    assert len(report["biggest_gaps"]) == 3
    assert len(report["top_opportunities"]) == 3
    assert len(report["losing_questions"]) == 5


def test_generate_analyst_report_falls_back_to_text_when_parsed_is_none():
    run_id = _make_linked_run()
    with (
        patch.object(aeo_analyst, "GOOGLE_API_KEY", "fake-key"),
        patch("open_aeo.gemini_client.get_gemini_client") as mock_get_client,
    ):
        mock_client = MagicMock()
        mock_client.models.generate_content.return_value = _fake_response(parsed=None, text=_FAKE_REPORT.model_dump_json())
        mock_get_client.return_value = mock_client

        report = generate_analyst_report(run_id)

    assert report["overall_score"] == 55


def test_generate_analyst_report_none_on_api_exception():
    run_id = _make_linked_run()
    with (
        patch.object(aeo_analyst, "GOOGLE_API_KEY", "fake-key"),
        patch("open_aeo.gemini_client.get_gemini_client", side_effect=RuntimeError("boom")),
    ):
        assert generate_analyst_report(run_id) is None


def test_build_evidence_payload_condenses_audit_categories_with_correct_keys():
    """Regression check: build_agent_run_report's audit.categories entries use
    "id"/"checks" (see reporting/data._group_checks_by_category), not
    "category_id"/"check_results" — an earlier draft of _build_evidence_payload
    read the wrong keys and would have silently sent an empty categories list."""
    run_id = _make_linked_run()

    payload = aeo_analyst._build_evidence_payload(run_id)

    assert payload is not None
    category = payload["audit_framework"]["categories"][0]
    assert category["category_id"] == "structured_semantics"
    assert category["checks"][0]["check_id"] == "organization_schema"
