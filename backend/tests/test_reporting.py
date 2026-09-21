from tests.conftest import seed_default_property, seed_default_team
from open_aeo.core import service
from open_aeo.reporting import html
from open_aeo.reporting.data import (
    build_agent_run_report,
    build_audit_run_report,
    build_property_report,
    simplify_report,
)

# A hand-built analyst_report dict (the shape agent/tools/aeo_analyst.py's
# AeoAnalystReport.model_dump() produces) — injected directly into a
# build_agent_run_report() result for HTML-rendering tests, since these tests
# don't exercise the real LLM call (that's aeo_analyst's own test module).
_FAKE_ANALYST_REPORT = {
    "overall_score": 62,
    "retrieval": {"score": 70, "explanation": "Mostly crawlable, one blocked path."},
    "intent_coverage": {"score": 55, "explanation": "Missing comparison content."},
    "evidence_strength": {"score": 60, "explanation": "A few third-party citations."},
    "content_integrity": {"score": 75, "explanation": "No conflicting claims found."},
    "freshness": {"score": 50, "explanation": "Pricing page hasn't updated in months."},
    "ai_visibility": {
        "brand_visibility_pct": 30, "citation_rate_pct": 20, "citation_share_pct": 25,
        "competitor_benchmark_name": "CompetitorA", "competitor_benchmark_score": 65,
        "whats_happening": "Acme trails CompetitorA on citations across tested prompts.",
    },
    "biggest_gaps": [
        {"title": "No comparison content", "why_it_matters": "Buyers ask for it directly.", "evidence": "0/2 questions cited acme.com"},
        {"title": "Stale pricing page", "why_it_matters": "AI can't confirm current pricing.", "evidence": "Last updated 2025-01-01"},
        {"title": "Thin author signals", "why_it_matters": "Reduces trust for citation.", "evidence": "No author bios found"},
    ],
    "top_opportunities": [
        {"rank": 1, "action": "Publish a head-to-head comparison page", "impact": "High", "effort": "Medium", "why": "Closes the biggest gap.", "do_this": "Write a CompetitorA vs Acme page."},
        {"rank": 2, "action": "Strengthen machine-readable authority", "impact": "High", "effort": "Low", "why": "Improves citation odds.", "do_this": "Add Organization + Author schema."},
        {"rank": 3, "action": "Refresh pricing page", "impact": "Medium", "effort": "Low", "why": "Removes a freshness red flag.", "do_this": "Update the pricing table and its date."},
    ],
    "losing_questions": [
        {"question": "How does Acme compare to CompetitorA?", "who_wins_today": "CompetitorA", "why": "Only the competitor's page was cited."},
    ],
    "thirty_day_plan": {"fix": "Unblock the crawled pricing path.", "create": "Publish the comparison page.", "build": "Get one third-party citation."},
}


# --- html.py's evidence filter --------------------------------------------------


def test_format_evidence_none_or_empty():
    assert html._format_evidence(None) == ""
    assert html._format_evidence({}) == ""


def test_format_evidence_dict():
    assert html._format_evidence({"status_code": 200, "url": "https://acme.com"}) == "status_code: 200; url: https://acme.com"


def test_format_evidence_truncates_long_lists():
    result = html._format_evidence({"matched": ["a", "b", "c", "d", "e", "f"]})
    assert result == "matched: a, b, c, d, e, +1 more"


def _make_agent_run(company_domain="acme.com"):
    prop = seed_default_property(company_domain, "Acme Inc")
    _, team = seed_default_team()
    run_id = service.create_agent_run(
        trigger="cli",
        company_name="Acme Inc",
        company_domain=company_domain,
        competitors=["CompetitorA"],
        question_count=2,
        team_id=team["id"],
        property_id=prop["id"],
    )
    service.record_audit_finding(
        run_id=run_id,
        question="What's the best tool for X?",
        engine="gemini",
        brand_mentioned=True,
        brand_cited=True,
        competitor_mentioned=["CompetitorA"],
        raw_excerpt="Acme is a great choice.",
        signal_type="discoverability",
    )
    service.complete_agent_run(
        run_id,
        status="completed",
        summary={"discoverability": 1.0, "citation_rate": 1.0, "authority": 0.5},
        engines=["gemini"],
        visited_urls=[
            {"url": "https://acme.com/robots.txt", "purpose": "checked robots.txt for crawl directives", "outcome": "HTTP 200", "at": "2026-01-01T00:00:00+00:00"}
        ],
    )
    service.create_recommendation(
        run_id=run_id,
        company_domain=company_domain,
        surface="content",
        signal_type="citation_rate",
        title="Publish comparison content",
        description="No head-to-head content exists.",
        rationale="0/2 questions cited acme.com.",
        priority="high",
        evidence={"questions_checked": 2, "citations_found": 0},
    )
    return run_id, prop


def _make_audit_run(company_domain="acme.com"):
    prop = seed_default_property(company_domain, "Acme Inc")
    _, team = seed_default_team()
    run_id = service.record_audit_run(
        company_name="Acme Inc",
        company_domain=company_domain,
        competitors=[],
        mode="quick",
        overall_score=42.0,
        overall_verdict="fail",
        category_scores=[
            {"id": "structured_semantics", "name": "Structured Semantics", "score": 42.0, "verdict": "fail", "weight": 13}
        ],
        check_results=[
            {
                "check_id": "organization_schema",
                "raw_value": 0,
                "score": 0.0,
                "skipped": False,
                "skip_reason": None,
                "evidence": {"found": False, "checked_url": "https://acme.com"},
                "confidence": 0.9,
            }
        ],
        recommendations=[
            {
                "check_id": "organization_schema",
                "category_id": "structured_semantics",
                "title": "Add Organization schema",
                "severity": "high",
                "score": 0.0,
                "root_cause": "No JSON-LD Organization block found.",
                "business_impact": "LLMs can't confidently identify the company.",
                "how_to_fix": "Add an Organization JSON-LD block to the homepage.",
                "estimated_effort": "S",
                "expected_score_gain_check": 100.0,
                "expected_category_score_gain": 9.0,
                "expected_ai_visibility_gain": "Medium",
            }
        ],
        team_id=team["id"],
        property_id=prop["id"],
        visited_urls=[
            {"url": "https://www.googleapis.com/pagespeedonline/v5/runPagespeed", "purpose": "PageSpeed Insights performance check (mobile)", "outcome": "HTTP 200", "at": "2026-01-01T00:00:00+00:00"}
        ],
        citation_findings=[
            {
                "question": "What's the best tool for X?",
                "engines": {"gemini": {"mentioned": True, "cited": True, "cited_urls": ["https://acme.com"], "competitor_mentioned": ["CompetitorA"]}},
            }
        ],
    )
    return run_id, prop


# --- build_agent_run_report ---------------------------------------------------


def test_build_agent_run_report_shape():
    run_id, prop = _make_agent_run()
    data = build_agent_run_report(run_id, [prop["id"]])

    assert data["kind"] == "aeo_run"
    assert data["company_domain"] == "acme.com"
    assert data["findings_by_engine"]["gemini"] == {"mentioned": 1, "cited": 1, "total": 1}
    assert len(data["recommendations"]) == 1
    assert data["recommendations"][0]["title"] == "Publish comparison content"


def test_build_agent_run_report_respects_visibility():
    run_id, _prop = _make_agent_run()
    assert build_agent_run_report(run_id, []) is None


def test_render_agent_run_html_contains_key_facts():
    run_id, prop = _make_agent_run()
    data = build_agent_run_report(run_id, [prop["id"]])
    out = html.render_agent_run(data)

    assert "acme.com" in out
    # No analyst_report was generated for this run (test fixtures don't call the
    # LLM) — the template falls back to an explanatory message rather than
    # fabricating scores. See test_render_agent_run_html_shows_analyst_report_
    # sections below for the with-a-report case.
    assert data["analyst_report"] is None
    assert "No executive report was generated" in out


def test_render_agent_run_html_shows_analyst_report_sections():
    run_id, prop = _make_agent_run()
    audit_run_id = service.record_audit_run(
        company_name="Acme Inc",
        company_domain="acme.com",
        competitors=[],
        mode="quick",
        overall_score=42.0,
        overall_verdict="fail",
        category_scores=[
            {"id": "structured_semantics", "name": "Structured Semantics", "score": 42.0, "verdict": "fail", "weight": 13}
        ],
        check_results=[
            {"check_id": "organization_schema", "raw_value": 0, "score": 0.0, "skipped": False, "skip_reason": None}
        ],
        recommendations=[
            {
                "check_id": "organization_schema",
                "category_id": "structured_semantics",
                "title": "Add Organization schema",
                "severity": "high",
                "score": 0.0,
                "root_cause": "No JSON-LD Organization block found.",
                "business_impact": "LLMs can't confidently identify the company.",
                "how_to_fix": "Add an Organization JSON-LD block to the homepage.",
                "estimated_effort": "S",
                "expected_score_gain_check": 100.0,
                "expected_category_score_gain": 9.0,
                "expected_ai_visibility_gain": "Medium",
            }
        ],
        team_id=service.get_agent_run(run_id)["team_id"],
        property_id=prop["id"],
    )
    service.link_audit_run_to_agent_run(run_id, audit_run_id)

    data = build_agent_run_report(run_id, [prop["id"]])
    assert data["audit"] is not None
    assert data["audit"]["overall_score"] == 42.0
    assert data["audit"]["categories"][0]["id"] == "structured_semantics"
    assert data["audit"]["categories"][0]["checks"][0]["check_id"] == "organization_schema"

    data["analyst_report"] = _FAKE_ANALYST_REPORT
    out = html.render_agent_run(data)
    assert "Executive Snapshot" in out
    assert "AI Visibility" in out
    assert "Biggest Gaps" in out
    assert "Top Opportunities" in out
    assert "Questions You're Losing" in out
    assert "30-Day AEO Plan" in out
    assert "No comparison content" in out
    assert "Publish a head-to-head comparison page" in out
    # Executive Snapshot leads, then the rest follow in the spec's own order.
    assert (
        out.index("Executive Snapshot")
        < out.index("AI Visibility")
        < out.index("Biggest Gaps")
        < out.index("Top Opportunities")
        < out.index("Questions You're Losing")
        < out.index("30-Day AEO Plan")
    )


def test_build_agent_run_report_has_no_audit_section_when_unlinked():
    run_id, prop = _make_agent_run()
    data = build_agent_run_report(run_id, [prop["id"]])
    assert data["audit"] is None


def test_build_agent_run_report_includes_visited_urls():
    run_id, prop = _make_agent_run()
    data = build_agent_run_report(run_id, [prop["id"]])
    assert data["visited_urls"] == [
        {"url": "https://acme.com/robots.txt", "purpose": "checked robots.txt for crawl directives", "outcome": "HTTP 200", "at": "2026-01-01T00:00:00+00:00"}
    ]


def test_build_agent_run_report_still_includes_raw_evidence_for_json_consumers():
    """The HTML report no longer renders per-question citation findings or visited
    URLs directly (see agent_run.html's Analyst-report-only structure), but
    build_agent_run_report's dict — the ?format=json response, and the evidence
    aeo_analyst.py's LLM call is grounded in — still carries them."""
    run_id, prop = _make_agent_run()
    data = build_agent_run_report(run_id, [prop["id"]])

    assert data["visited_urls"][0]["url"] == "https://acme.com/robots.txt"
    assert data["visited_urls"][0]["purpose"] == "checked robots.txt for crawl directives"
    assert data["citation_findings"][0]["question"] == "What's the best tool for X?"
    assert data["citation_findings"][0]["engines"]["gemini"]["competitor_mentioned"] == ["CompetitorA"]
    assert data["recommendations"][0]["evidence"]["questions_checked"] == 2


def test_build_agent_run_report_includes_recommendation_score_gain_fields():
    """Score-gain fields no longer render directly in HTML (Biggest Gaps/Top
    Opportunities are LLM synthesis now, not a raw recommendation dump), but
    they're still in the data dict the JSON API and the LLM's evidence payload
    both draw from."""
    run_id, prop = _make_agent_run()
    audit_run_id, _ = _make_audit_run("acme.com")
    service.link_audit_run_to_agent_run(run_id, audit_run_id)
    data = build_agent_run_report(run_id, [prop["id"]])

    rec = data["audit"]["recommendations"][0]
    assert rec["expected_score_gain_check"] == 100.0
    assert rec["expected_category_score_gain"] == 9.0
    assert rec["expected_ai_visibility_gain"] == "Medium"
    check = data["audit"]["categories"][0]["checks"][0]
    assert check["evidence"]["checked_url"] == "https://acme.com"
    assert check["confidence"] == 0.9


# --- build_audit_run_report -----------------------------------------------------


def test_build_audit_run_report_groups_checks_by_category():
    run_id, prop = _make_audit_run()
    data = build_audit_run_report(run_id, [prop["id"]])

    assert data["kind"] == "audit_run"
    assert len(data["categories"]) == 1
    category = data["categories"][0]
    assert category["id"] == "structured_semantics"
    assert len(category["checks"]) == 1
    assert category["checks"][0]["check_id"] == "organization_schema"
    assert len(data["recommendations"]) == 1


def test_build_audit_run_report_respects_visibility():
    run_id, _prop = _make_audit_run()
    assert build_audit_run_report(run_id, []) is None


def test_render_audit_run_html_contains_key_facts():
    run_id, prop = _make_audit_run()
    data = build_audit_run_report(run_id, [prop["id"]])
    out = html.render_audit_run(data)

    assert "acme.com" in out
    assert "Add Organization schema" in out
    assert "Structured Semantics" in out


def test_build_audit_run_report_includes_visited_urls_and_citation_findings():
    run_id, prop = _make_audit_run()
    data = build_audit_run_report(run_id, [prop["id"]])

    assert data["visited_urls"][0]["purpose"] == "PageSpeed Insights performance check (mobile)"
    assert data["citation_findings"][0]["question"] == "What's the best tool for X?"


def test_render_audit_run_html_shows_urls_visited_and_questions_tested():
    run_id, prop = _make_audit_run()
    data = build_audit_run_report(run_id, [prop["id"]])
    out = html.render_audit_run(data)

    assert "URLs visited" in out
    assert "runPagespeed" in out
    assert "Questions tested" in out
    assert "best tool for X" in out
    assert "also mentioned: CompetitorA" in out
    assert "check +100.0 pts" in out
    assert "category +9.0 pts" in out
    assert "AI visibility: Medium" in out
    assert "checked_url: https://acme.com" in out
    assert "90%" in out


# --- build_property_report ------------------------------------------------------


def test_build_property_report_combines_latest_of_each():
    domain = "rollup.com"
    agent_run_id, prop = _make_agent_run(domain)
    audit_run_id, _ = _make_audit_run(domain)  # same team+domain -> same property

    user, _ = seed_default_team()
    data = build_property_report(prop["public_id"], user["id"])

    assert data["kind"] == "property"
    assert data["property"]["company_domain"] == domain
    assert data["latest_agent_run"]["run_id"] == agent_run_id
    assert data["latest_audit_run"]["run_id"] == audit_run_id
    assert len(data["backlog"]) == 1  # the recommendation from _make_agent_run


def test_build_property_report_handles_missing_runs():
    owner, team = seed_default_team()
    prop = service.get_or_create_property(team["id"], "Bare Co", "bare.co", actor_user_id=owner["id"])

    data = build_property_report(prop["public_id"], owner["id"])

    assert data["latest_agent_run"] is None
    assert data["latest_audit_run"] is None
    assert data["backlog"] == []


def test_build_property_report_404_when_not_visible():
    _run_id, prop = _make_agent_run("other-team.com")

    stranger = service.create_user_if_missing("stranger@example.com", "Stranger")
    service.create_team("Stranger Team", owner_user_id=stranger["id"])

    assert build_property_report(prop["public_id"], stranger["id"]) is None


def test_render_property_html_reflects_empty_state():
    owner, team = seed_default_team()
    prop = service.get_or_create_property(team["id"], "Bare Co", "bare.co", actor_user_id=owner["id"])
    data = build_property_report(prop["public_id"], owner["id"])
    out = html.render_property(data)

    assert "bare.co" in out
    assert "No AEO Agent run yet" in out
    assert "No Audit Framework run yet" in out


# --- simplify_report -----------------------------------------------------------


def test_simplify_report_aeo_run_drops_deep_only_fields():
    run_id, prop = _make_agent_run()
    audit_run_id, _ = _make_audit_run("acme.com")
    service.link_audit_run_to_agent_run(run_id, audit_run_id)
    data = build_agent_run_report(run_id, [prop["id"]])

    simplified = simplify_report(data)

    assert set(simplified.keys()) == {
        "kind", "run_id", "company_name", "company_domain", "competitors", "status",
        "summary", "narrative_summary", "deltas", "analyst_report", "recommendations",
        "started_at", "completed_at", "engines", "generated_at", "audit",
    }
    assert simplified["recommendations"] == data["recommendations"]
    assert set(simplified["audit"].keys()) == {"run_id", "mode", "overall_score", "overall_verdict", "recommendations"}
    assert simplified["audit"]["overall_score"] == data["audit"]["overall_score"]


def test_simplify_report_aeo_run_with_no_linked_audit():
    run_id, prop = _make_agent_run()
    data = build_agent_run_report(run_id, [prop["id"]])

    simplified = simplify_report(data)

    assert simplified["audit"] is None


def test_simplify_report_audit_run_drops_deep_only_fields():
    run_id, prop = _make_audit_run()
    data = build_audit_run_report(run_id, [prop["id"]])

    simplified = simplify_report(data)

    assert set(simplified.keys()) == {
        "kind", "run_id", "company_name", "company_domain", "competitors", "mode",
        "overall_score", "overall_verdict", "recommendations", "created_at", "generated_at",
    }
    assert "categories" not in simplified
    assert "visited_urls" not in simplified
    assert "citation_findings" not in simplified
    assert simplified["overall_score"] == data["overall_score"]


def test_simplify_report_property_recursively_simplifies_nested_runs_and_caps_backlog():
    domain = "rollup-simple.com"
    agent_run_id, prop = _make_agent_run(domain)
    audit_run_id, _ = _make_audit_run(domain)
    for i in range(12):
        service.create_recommendation(
            run_id=agent_run_id, company_domain=domain, surface="content", signal_type="discoverability",
            title=f"Rec {i}", description="d", rationale="r", priority="low",
        )

    user, _ = seed_default_team()
    data = build_property_report(prop["public_id"], user["id"])
    assert len(data["backlog"]) == 13  # 12 + the one from _make_agent_run

    simplified = simplify_report(data)

    assert set(simplified.keys()) == {"kind", "property", "latest_agent_run", "latest_audit_run", "backlog", "generated_at"}
    assert len(simplified["backlog"]) == 10
    assert "citation_findings" not in simplified["latest_agent_run"]
    assert "categories" not in simplified["latest_audit_run"]
    assert simplified["latest_agent_run"]["run_id"] == agent_run_id
    assert simplified["latest_audit_run"]["run_id"] == audit_run_id


def test_simplify_report_property_handles_missing_nested_runs():
    owner, team = seed_default_team()
    prop = service.get_or_create_property(team["id"], "Bare Simple Co", "baresimple.co", actor_user_id=owner["id"])
    data = build_property_report(prop["public_id"], owner["id"])

    simplified = simplify_report(data)

    assert simplified["latest_agent_run"] is None
    assert simplified["latest_audit_run"] is None
    assert simplified["backlog"] == []


def test_simplify_report_rejects_unknown_kind():
    import pytest

    with pytest.raises(ValueError):
        simplify_report({"kind": "not_a_real_kind"})


# --- narrative_summary / deltas ---------------------------------------------------

_FULL_SUMMARY = {
    "discoverability": 0.3, "discoverability_count": 3, "discoverability_total": 10,
    "citation_rate": 0.2, "citation_count": 1, "citation_total": 5,
    "authority": 0.6, "authority_count": 3, "authority_total": 5,
    "brand_sentiment": {
        "positive_pct": 0.5, "neutral_pct": 0.5, "negative_pct": 0.0, "classified_count": 2,
        "positive_count": 1, "neutral_count": 1, "negative_count": 0,
    },
    "visibility_leaderboard": [
        {"name": "CompetitorA", "is_brand": False, "visibility_pct": 0.5},
        {"name": "Acme Inc", "is_brand": True, "visibility_pct": 0.3},
    ],
    "total_findings": 10,
}


def test_narrative_summary_states_counts_rank_sentiment_and_extremes():
    run_id, prop = _make_agent_run()
    service.complete_agent_run(run_id, status="completed", summary=_FULL_SUMMARY)

    data = build_agent_run_report(run_id, [prop["id"]])

    assert data["narrative_summary"] is not None
    assert "3 of 10 tested responses (30%)" in data["narrative_summary"]
    assert "ranks Acme Inc #2 of 2 tracked brands" in data["narrative_summary"]
    assert "Sentiment reads positive in 1 of 2 brand mentions" in data["narrative_summary"]
    assert "Authority is the strongest signal" in data["narrative_summary"]
    assert "Citation share has the most room to improve" in data["narrative_summary"]


def test_narrative_summary_none_when_no_findings_scored():
    run_id, prop = _make_agent_run()
    service.complete_agent_run(run_id, status="completed", summary={"total_findings": 0})

    data = build_agent_run_report(run_id, [prop["id"]])

    assert data["narrative_summary"] is None


def test_deltas_none_without_a_previous_completed_run():
    run_id, prop = _make_agent_run()
    service.complete_agent_run(run_id, status="completed", summary=_FULL_SUMMARY)

    data = build_agent_run_report(run_id, [prop["id"]])

    assert data["deltas"] is None


def test_deltas_computed_against_previous_completed_run():
    run_id_1, prop = _make_agent_run("delta.com")
    service.complete_agent_run(run_id_1, status="completed", summary=_FULL_SUMMARY)

    later_summary = {
        **_FULL_SUMMARY,
        "discoverability": 0.5,
        "brand_sentiment": {**_FULL_SUMMARY["brand_sentiment"], "positive_pct": 0.75, "classified_count": 4, "positive_count": 3},
        "visibility_leaderboard": [
            {"name": "Acme Inc", "is_brand": True, "visibility_pct": 0.5},
            {"name": "CompetitorA", "is_brand": False, "visibility_pct": 0.3},
        ],
    }
    _, team = seed_default_team()
    run_id_2 = service.create_agent_run(
        trigger="cli", company_name="Acme Inc", company_domain="delta.com", competitors=["CompetitorA"],
        question_count=2, team_id=team["id"], property_id=prop["id"],
    )
    service.complete_agent_run(run_id_2, status="completed", summary=later_summary)

    data = build_agent_run_report(run_id_2, [prop["id"]])

    assert data["deltas"]["previous_run_id"] == run_id_1
    assert data["deltas"]["discoverability"] == 20.0  # 30% -> 50%, in percentage points
    assert data["deltas"]["positive_sentiment"] == 25.0  # 50% -> 75%
    assert data["deltas"]["rank"] == 1  # now ahead of CompetitorA
    assert data["deltas"]["previous_rank"] == 2


# --- level-gated HTML rendering --------------------------------------------------


def test_render_agent_run_html_shows_fallback_when_no_analyst_report():
    run_id, prop = _make_agent_run()
    data = build_agent_run_report(run_id, [prop["id"]])
    assert data["analyst_report"] is None

    out = html.render_agent_run(data)

    assert "No executive report was generated" in out
    assert "Executive Snapshot" not in out


def test_render_agent_run_html_analyst_report_same_regardless_of_level():
    """The Analyst report has no simple/deep split (see its own spec) — level is
    still accepted for URL/API backward compatibility but no longer changes what
    the HTML report renders."""
    run_id, prop = _make_agent_run()
    data = build_agent_run_report(run_id, [prop["id"]])
    data["analyst_report"] = _FAKE_ANALYST_REPORT

    simple_out = html.render_agent_run({**data, "level": "simple"})
    deep_out = html.render_agent_run({**data, "level": "deep"})

    assert "Executive Snapshot" in simple_out
    assert "Executive Snapshot" in deep_out


def test_render_audit_run_html_level_simple_hides_detailed_data():
    run_id, prop = _make_audit_run()
    data = build_audit_run_report(run_id, [prop["id"]])

    simple_out = html.render_audit_run({**data, "level": "simple"})
    deep_out = html.render_audit_run({**data, "level": "deep"})

    assert "<h2>Detailed data</h2>" not in simple_out
    assert "Add Organization schema" in simple_out  # Highlights still shown

    assert "<h2>Detailed data</h2>" in deep_out


def test_render_property_html_level_simple_caps_backlog_and_hides_full_reports_links():
    domain = "rollup-html-simple.com"
    agent_run_id, prop = _make_agent_run(domain)
    _make_audit_run(domain)
    for i in range(12):
        service.create_recommendation(
            run_id=agent_run_id, company_domain=domain, surface="content", signal_type="discoverability",
            title=f"Rec {i}", description="longform description text", rationale="r", priority="low",
        )
    user, _ = seed_default_team()
    data = build_property_report(prop["public_id"], user["id"])

    simple_out = html.render_property({**data, "level": "simple"})
    deep_out = html.render_property({**data, "level": "deep"})

    assert "Full reports" not in simple_out
    assert "+ 3 more" in simple_out  # 13 total, capped at 10
    assert "longform description text" not in simple_out  # description dropped at simple

    assert "Full reports" in deep_out
    assert "longform description text" in deep_out
