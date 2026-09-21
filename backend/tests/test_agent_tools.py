import inspect
from unittest.mock import MagicMock, patch

import pytest
import requests

from open_aeo.agent.tools import (
    _site_fetch,
    audience_writer,
    audit_scoring,
    citation_check,
    competitive_signal_writer,
    positioning_context,
    positioning_writer,
    recommendation_writer,
    reddit_mention_writer,
    reddit_search,
    technical_scan,
    voc_synthesis,
    voc_writer,
)
from tests.conftest import seed_default_property, seed_default_team
from open_aeo.core import service


class FakeState(dict):
    """Minimal stand-in for ADK's ToolContext.state (dict-like)."""


class FakeToolContext:
    def __init__(self, state: dict):
        self.state = FakeState(state)


def _make_run():
    prop = seed_default_property()
    _, team = seed_default_team()
    return service.create_agent_run(
        trigger="cli",
        company_name="Acme Inc",
        company_domain="acme.com",
        competitors=["CompetitorA"],
        question_count=2,
        team_id=team["id"],
        property_id=prop["id"],
    )


def _make_research_run():
    prop = seed_default_property()
    _, team = seed_default_team()
    return service.create_research_run(
        trigger="cli",
        competitors=["CompetitorA"],
        team_id=team["id"],
        property_id=prop["id"],
    )


def _make_positioning_run():
    prop = seed_default_property()
    _, team = seed_default_team()
    return service.create_positioning_run(trigger="cli", team_id=team["id"], property_id=prop["id"])


# --- technical_scan ---------------------------------------------------------


def test_scan_site_detects_organization_schema():
    ctx = FakeToolContext({"company_domain": "acme.com", "company_name": "Acme Inc"})

    ld_json_html = """
    <html><head>
    <script type="application/ld+json">{"@type": "Organization", "name": "Acme"}</script>
    </head></html>
    """

    def fake_get(url, timeout=None, headers=None):
        resp = MagicMock()
        if url.endswith("/robots.txt"):
            resp.status_code = 200
        elif url.endswith("/sitemap.xml"):
            resp.status_code = 404
        elif url.endswith("/llms.txt"):
            resp.status_code = 404
        else:
            resp.status_code = 200
            resp.text = ld_json_html
        return resp

    with (
        patch.object(_site_fetch.requests, "get", side_effect=fake_get),
        patch.object(technical_scan, "fetch_wikipedia_extract", return_value=None),
    ):
        result = technical_scan.scan_site(ctx)

    assert result["has_robots_txt"] is True
    assert result["has_sitemap_xml"] is False
    assert result["has_organization_schema"] is True
    assert result["wikipedia_extract"] == ""
    assert ctx.state["technical_findings"] == result


def test_scan_site_handles_request_failure():
    ctx = FakeToolContext({"company_domain": "doesnotexist.invalid", "company_name": "Nonexistent Co"})

    with (
        patch.object(_site_fetch.requests, "get", side_effect=requests.ConnectionError("boom")),
        patch.object(technical_scan, "fetch_wikipedia_extract", return_value=None),
    ):
        result = technical_scan.scan_site(ctx)

    assert result["has_robots_txt"] is False
    assert result["structured_data_types"] == []


def test_scan_site_extracts_content_signals_for_reddit_query_stage():
    ctx = FakeToolContext({"company_domain": "acme.com", "company_name": "Acme Inc"})

    home_html = """
    <html><head>
    <title>Acme — Widget Automation for Teams</title>
    <meta name="description" content="Acme helps teams automate widget production.">
    <meta property="og:description" content="OG: automate widgets at scale.">
    </head><body><script>ignored();</script><p>Welcome to Acme, the widget automation platform.</p></body></html>
    """

    def fake_get(url, timeout=None, headers=None):
        resp = MagicMock()
        resp.status_code = 200
        resp.text = home_html
        return resp

    with (
        patch.object(_site_fetch.requests, "get", side_effect=fake_get),
        patch.object(technical_scan, "fetch_wikipedia_extract", return_value=None),
    ):
        result = technical_scan.scan_site(ctx)

    assert result["page_title"] == "Acme — Widget Automation for Teams"
    assert result["meta_description"] == "Acme helps teams automate widget production."
    assert result["og_description"] == "OG: automate widgets at scale."
    assert "ignored()" not in result["text_excerpt"]
    assert "widget automation platform" in result["text_excerpt"]


def test_scan_site_includes_wikipedia_extract_when_resolved():
    ctx = FakeToolContext({"company_domain": "acme.com", "company_name": "Acme Inc"})

    def fake_get(url, timeout=None, headers=None):
        resp = MagicMock()
        resp.status_code = 404
        return resp

    with (
        patch.object(_site_fetch.requests, "get", side_effect=fake_get),
        patch.object(technical_scan, "fetch_wikipedia_extract", return_value="Acme Inc is a company."),
    ):
        result = technical_scan.scan_site(ctx)

    assert result["wikipedia_extract"] == "Acme Inc is a company."


# --- audit_scoring -----------------------------------------------------------


def test_compute_scores_aggregates_findings():
    findings = [
        {"engine": "gemini", "brand_mentioned": True, "brand_cited": True, "competitor_mentioned": []},
        {"engine": "gemini", "brand_mentioned": False, "brand_cited": False, "competitor_mentioned": ["CompetitorA"]},
        {"engine": "anthropic", "brand_mentioned": True, "brand_cited": False, "competitor_mentioned": []},
    ]
    ctx = FakeToolContext(
        {"audit_findings": findings, "company_name": "Acme Inc", "competitors": ["CompetitorA"]}
    )

    scores = audit_scoring.compute_scores(ctx)

    assert scores["discoverability"] == pytest.approx(2 / 3, abs=1e-4)
    assert scores["discoverability_count"] == 2
    assert scores["discoverability_total"] == 3
    assert scores["citation_rate"] == pytest.approx(1 / 2, abs=1e-4)  # only gemini findings are grounded-capable
    assert scores["citation_count"] == 1
    assert scores["citation_total"] == 2
    assert scores["authority"] == pytest.approx(2 / 3, abs=1e-4)  # 2 brand mentions vs 1 competitor mention
    assert scores["authority_count"] == 2
    assert scores["authority_total"] == 3
    assert scores["visibility_leaderboard"] == [
        {"name": "Acme Inc", "is_brand": True, "visibility_pct": pytest.approx(2 / 3, abs=1e-4)},
        {"name": "CompetitorA", "is_brand": False, "visibility_pct": pytest.approx(1 / 3, abs=1e-4)},
    ]
    assert ctx.state["audit_scores"] == scores


def test_compute_scores_handles_empty_findings():
    ctx = FakeToolContext({"audit_findings": []})
    scores = audit_scoring.compute_scores(ctx)
    assert scores == {
        "discoverability": 0.0,
        "discoverability_count": 0,
        "discoverability_total": 0,
        "citation_rate": 0.0,
        "citation_count": 0,
        "citation_total": 0,
        "authority": 0.0,
        "authority_count": 0,
        "authority_total": 0,
        "brand_sentiment": {
            "positive_pct": 0.0,
            "neutral_pct": 0.0,
            "negative_pct": 0.0,
            "classified_count": 0,
            "positive_count": 0,
            "neutral_count": 0,
            "negative_count": 0,
        },
        "visibility_leaderboard": [],
        "total_findings": 0,
    }


def test_compute_scores_leaderboard_ranks_a_zero_mention_competitor_last():
    findings = [
        {"engine": "gemini", "brand_mentioned": True, "brand_cited": True, "competitor_mentioned": []},
    ]
    ctx = FakeToolContext(
        {"audit_findings": findings, "company_name": "Acme Inc", "competitors": ["CompetitorA", "CompetitorB"]}
    )

    scores = audit_scoring.compute_scores(ctx)

    assert scores["visibility_leaderboard"] == [
        {"name": "Acme Inc", "is_brand": True, "visibility_pct": 1.0},
        {"name": "CompetitorA", "is_brand": False, "visibility_pct": 0.0},
        {"name": "CompetitorB", "is_brand": False, "visibility_pct": 0.0},
    ]


# --- recommendation_writer ----------------------------------------------------


def test_write_recommendation_persists_to_core():
    run_id = _make_run()
    ctx = FakeToolContext({"run_id": run_id, "company_domain": "acme.com"})

    result = recommendation_writer.write_recommendation(
        surface="content",
        signal_type="citation_rate",
        title="Publish a comparison page",
        description="desc",
        rationale="rationale",
        priority="high",
        estimated_effort="M",
        tool_context=ctx,
        evidence={"gap_count": 2},
    )

    assert result["status"] == "created"
    user, _ = seed_default_team()
    rec = service.get_recommendation(result["recommendation_id"], service.list_visible_property_ids(user["id"]))
    assert rec["estimated_effort"] == "M"
    assert rec["title"] == "Publish a comparison page"
    assert rec["company_domain"] == "acme.com"
    assert rec["source_run_id"] == run_id
    # The LLM-supplied evidence key is preserved alongside the server-computed reach.
    assert rec["evidence"]["gap_count"] == 2
    assert rec["evidence"]["reach"] == {"gap_count": 0, "total_count": 0, "example_questions": []}


def test_write_recommendation_injects_reach_even_without_llm_supplied_evidence():
    run_id = _make_run()
    service.record_audit_finding(
        run_id=run_id, question="best tool for X?", engine="gemini",
        brand_mentioned=True, brand_cited=False, competitor_mentioned=["CompetitorA"],
        raw_excerpt="...", signal_type="citation_rate",
    )
    ctx = FakeToolContext({"run_id": run_id, "company_domain": "acme.com"})

    result = recommendation_writer.write_recommendation(
        surface="content",
        signal_type="citation_rate",
        title="Publish a comparison page",
        description="desc",
        rationale="rationale",
        priority="high",
        estimated_effort="M",
        tool_context=ctx,
    )

    user, _ = seed_default_team()
    rec = service.get_recommendation(result["recommendation_id"], service.list_visible_property_ids(user["id"]))
    assert rec["evidence"] == {"reach": {"gap_count": 1, "total_count": 1, "example_questions": ["best tool for X?"]}}


def test_write_recommendation_reach_overrides_llm_guessed_reach_key():
    # If the LLM ever populates its own "reach" key despite the prompt telling it
    # not to, the server-computed value must win — never trust an LLM-guessed count.
    run_id = _make_run()
    ctx = FakeToolContext({"run_id": run_id, "company_domain": "acme.com"})

    result = recommendation_writer.write_recommendation(
        surface="content",
        signal_type="citation_rate",
        title="Publish a comparison page",
        description="desc",
        rationale="rationale",
        priority="high",
        estimated_effort="M",
        tool_context=ctx,
        evidence={"reach": "affects most buyers, probably"},
    )

    user, _ = seed_default_team()
    rec = service.get_recommendation(result["recommendation_id"], service.list_visible_property_ids(user["id"]))
    assert rec["evidence"]["reach"] == {"gap_count": 0, "total_count": 0, "example_questions": []}


# --- citation_check -----------------------------------------------------------


def test_check_citations_queries_only_enabled_engines_and_persists_findings():
    run_id = _make_run()
    ctx = FakeToolContext(
        {
            "run_id": run_id,
            "company_name": "Acme Inc",
            "company_domain": "acme.com",
            "competitors": ["CompetitorA"],
            "buyer_questions": {"questions": ["What is the best tool for X?"]},
        }
    )

    with (
        patch.object(citation_check, "ENABLED_ENGINES", ["gemini"]),
        patch.object(
            citation_check,
            "_query_gemini",
            return_value=(
                "Acme Inc is a solid choice, though CompetitorA is popular too.",
                ["https://acme.com/page"],
                {"input_tokens": 10, "output_tokens": 20},
            ),
        ) as mock_gemini,
        patch.object(
            citation_check, "classify_sentiment", return_value=("positive", "Calls it a solid choice.")
        ) as mock_sentiment,
    ):
        findings = citation_check.check_citations(ctx)

    mock_gemini.assert_called_once()
    mock_sentiment.assert_called_once()
    assert len(findings) == 1
    assert findings[0]["engine"] == "gemini"
    assert findings[0]["brand_mentioned"] is True
    assert findings[0]["brand_cited"] is True
    assert findings[0]["competitor_mentioned"] == ["CompetitorA"]
    assert findings[0]["sentiment"] == "positive"

    run = service.get_agent_run(run_id)
    assert len(run["findings"]) == 1
    assert run["findings"][0]["sentiment"] == "positive"

    usage = service.list_llm_usage_for_run(run_id)
    assert len(usage) == 1
    assert usage[0]["provider"] == "gemini"
    assert usage[0]["purpose"] == "citation_check"
    assert usage[0]["input_tokens"] == 10
    assert usage[0]["output_tokens"] == 20


def test_check_citations_one_engine_failure_does_not_lose_others():
    run_id = _make_run()
    ctx = FakeToolContext(
        {
            "run_id": run_id,
            "company_name": "Acme Inc",
            "company_domain": "acme.com",
            "competitors": [],
            "buyer_questions": {"questions": ["Q1"]},
        }
    )

    with (
        patch.object(citation_check, "ENABLED_ENGINES", ["gemini", "anthropic"]),
        patch.object(citation_check, "_query_gemini", side_effect=Exception("api down")),
        patch.object(
            citation_check, "_query_anthropic",
            return_value=("Acme Inc is great.", {"input_tokens": 5, "output_tokens": 8}),
        ),
        patch.object(citation_check, "classify_sentiment", return_value=("positive", "Calls it great.")),
    ):
        findings = citation_check.check_citations(ctx)

    assert len(findings) == 2
    gemini_finding = next(f for f in findings if f["engine"] == "gemini")
    anthropic_finding = next(f for f in findings if f["engine"] == "anthropic")
    assert "error" in gemini_finding["raw_excerpt"]
    assert gemini_finding["sentiment"] is None  # error finding: brand_mentioned is False, nothing to classify
    assert anthropic_finding["brand_mentioned"] is True
    assert anthropic_finding["sentiment"] == "positive"


def test_check_citations_hermes_is_mention_only():
    run_id = _make_run()
    ctx = FakeToolContext(
        {
            "run_id": run_id,
            "company_name": "Acme Inc",
            "company_domain": "acme.com",
            "competitors": ["CompetitorA"],
            "buyer_questions": {"questions": ["What is the best tool for X?"]},
        }
    )

    with (
        patch.object(citation_check, "ENABLED_ENGINES", ["hermes"]),
        patch.object(
            citation_check,
            "_query_hermes",
            return_value=(
                "Acme Inc and CompetitorA are both worth a look.",
                {"input_tokens": 7, "output_tokens": 12},
            ),
        ) as mock_hermes,
        patch.object(citation_check, "classify_sentiment", return_value=("neutral", "Lists it alongside a competitor.")),
    ):
        findings = citation_check.check_citations(ctx)

    mock_hermes.assert_called_once()
    assert len(findings) == 1
    assert findings[0]["engine"] == "hermes"
    assert findings[0]["brand_mentioned"] is True
    assert findings[0]["brand_cited"] is False
    assert findings[0]["competitor_mentioned"] == ["CompetitorA"]
    assert findings[0]["sentiment"] == "neutral"


# --- reddit_search -------------------------------------------------------------


def _fake_reddit_response(titles: list[str]):
    resp = MagicMock()
    resp.raise_for_status = MagicMock()
    resp.json.return_value = {
        "data": {
            "children": [
                {
                    "data": {
                        "subreddit_name_prefixed": "r/webdev",
                        "title": title,
                        "selftext": f"selftext for {title}",
                        "permalink": f"/r/webdev/comments/{i}/",
                        "score": 10,
                        "num_comments": 3,
                    }
                }
                for i, title in enumerate(titles)
            ]
        }
    }
    return resp


def test_search_reddit_collects_results_per_query():
    ctx = FakeToolContext({"reddit_query_plan": {"queries": ["best widget automation tool"]}})

    with (
        patch.object(reddit_search.requests, "get", return_value=_fake_reddit_response(["Widget tools?"])),
        patch.object(reddit_search.time, "sleep"),
    ):
        results = reddit_search.search_reddit(ctx)

    assert list(results.keys()) == ["best widget automation tool"]
    hits = results["best widget automation tool"]
    assert len(hits) == 1
    assert hits[0]["subreddit"] == "r/webdev"
    assert hits[0]["permalink"] == "https://www.reddit.com/r/webdev/comments/0/"
    assert ctx.state["reddit_results"] == results


def test_search_reddit_one_query_failure_does_not_lose_others():
    ctx = FakeToolContext(
        {"reddit_query_plan": {"queries": ["query that 403s", "query that works"]}}
    )

    def fake_get(url, params=None, headers=None, timeout=None):
        if params["q"] == "query that 403s":
            raise requests.HTTPError("403 Forbidden")
        return _fake_reddit_response(["A real result"])

    with (
        patch.object(reddit_search.requests, "get", side_effect=fake_get),
        patch.object(reddit_search.time, "sleep"),
    ):
        results = reddit_search.search_reddit(ctx)

    assert "error" in results["query that 403s"][0]
    assert results["query that works"][0]["title"] == "A real result"


def _reset_token_cache():
    reddit_search._token_cache["access_token"] = None
    reddit_search._token_cache["expires_at"] = 0.0


def test_get_access_token_returns_none_without_credentials():
    _reset_token_cache()
    with (
        patch.object(reddit_search, "REDDIT_CLIENT_ID", ""),
        patch.object(reddit_search, "REDDIT_CLIENT_SECRET", ""),
    ):
        assert reddit_search._get_access_token() is None


def test_get_access_token_fetches_and_caches():
    _reset_token_cache()
    token_response = MagicMock()
    token_response.raise_for_status = MagicMock()
    token_response.json.return_value = {"access_token": "tok-123", "expires_in": 3600}

    with (
        patch.object(reddit_search, "REDDIT_CLIENT_ID", "id"),
        patch.object(reddit_search, "REDDIT_CLIENT_SECRET", "secret"),
        patch.object(reddit_search.requests, "post", return_value=token_response) as mock_post,
    ):
        first = reddit_search._get_access_token()
        second = reddit_search._get_access_token()  # should reuse the cache, not re-fetch

    assert first == "tok-123"
    assert second == "tok-123"
    mock_post.assert_called_once()


def test_search_reddit_uses_oauth_url_and_bearer_header_when_token_available():
    _reset_token_cache()
    ctx = FakeToolContext({"reddit_query_plan": {"queries": ["best widget automation tool"]}})

    with (
        patch.object(reddit_search, "_get_access_token", return_value="tok-abc"),
        patch.object(
            reddit_search.requests, "get", return_value=_fake_reddit_response(["Widget tools?"])
        ) as mock_get,
        patch.object(reddit_search.time, "sleep"),
    ):
        reddit_search.search_reddit(ctx)

    call_kwargs = mock_get.call_args
    assert call_kwargs.args[0] == reddit_search.OAUTH_SEARCH_URL
    assert call_kwargs.kwargs["headers"]["Authorization"] == "Bearer tok-abc"


# --- reddit_mention_writer -----------------------------------------------------


def test_record_reddit_mention_persists_to_core():
    run_id = _make_run()
    ctx = FakeToolContext({"run_id": run_id})

    result = reddit_mention_writer.record_reddit_mention(
        subreddit="r/webdev",
        permalink="https://www.reddit.com/r/webdev/comments/abc/",
        post_title="What do you use for widget automation?",
        context_quote="someone recommended Acme in a top comment",
        sentiment="positive",
        mention_trigger="user asking for recommendations",
        tool_context=ctx,
        competing_alternatives=["CompetitorA"],
        search_query="widget automation tools",
    )

    assert result["status"] == "recorded"
    run = service.get_agent_run(run_id)
    assert len(run["reddit_mentions"]) == 1
    mention = run["reddit_mentions"][0]
    assert mention["subreddit"] == "r/webdev"
    assert mention["sentiment"] == "positive"
    assert mention["competing_alternatives"] == ["CompetitorA"]


def test_record_reddit_mention_rejects_invalid_sentiment():
    run_id = _make_run()
    ctx = FakeToolContext({"run_id": run_id})

    with pytest.raises(ValueError):
        reddit_mention_writer.record_reddit_mention(
            subreddit="r/webdev",
            permalink="https://www.reddit.com/r/webdev/comments/abc/",
            post_title="title",
            context_quote="quote",
            sentiment="mixed",
            mention_trigger="trigger",
            tool_context=ctx,
        )


# --- audience_writer -----------------------------------------------------------


def test_write_icp_and_write_persona_persist_to_core():
    research_run_id = _make_research_run()
    ctx = FakeToolContext({"research_run_id": research_run_id})

    icp_result = audience_writer.write_icp(
        segment_name="Growth-stage B2B SaaS",
        description="Series A-B companies scaling GTM.",
        pain_points=["fragmented tooling"],
        tool_context=ctx,
        evidence={"grounded_in": "technical_findings"},
    )
    assert icp_result["status"] == "created"

    persona_result = audience_writer.write_persona(
        icp_id=icp_result["icp_id"],
        name="Growth-stage VP of Marketing",
        role_title="VP Marketing",
        goals=["prove pipeline impact"],
        pain_points=["can't tell if content is working"],
        tool_context=ctx,
    )
    assert persona_result["status"] == "created"

    prop = seed_default_property()
    icps = service.list_icps_for_property(prop["id"])
    assert len(icps) == 1
    assert icps[0]["id"] == icp_result["icp_id"]
    assert len(icps[0]["personas"]) == 1
    assert icps[0]["personas"][0]["id"] == persona_result["persona_id"]


# --- competitive_signal_writer --------------------------------------------------


def test_write_competitive_signal_persists_to_core():
    research_run_id = _make_research_run()
    ctx = FakeToolContext({"research_run_id": research_run_id})

    result = competitive_signal_writer.write_competitive_signal(
        competitor_name="CompetitorA",
        signal_type="self_positioning",
        summary="Positions itself as the all-in-one alternative.",
        tool_context=ctx,
        source_url="https://competitora.com",
    )

    assert result["status"] == "created"
    prop = seed_default_property()
    signals = service.list_competitive_signals_for_property(prop["id"])
    assert len(signals) == 1
    assert signals[0]["id"] == result["competitive_signal_id"]
    assert signals[0]["competitor_name"] == "CompetitorA"


def test_write_competitive_signal_rejects_invalid_signal_type():
    research_run_id = _make_research_run()
    ctx = FakeToolContext({"research_run_id": research_run_id})

    with pytest.raises(ValueError):
        competitive_signal_writer.write_competitive_signal(
            competitor_name="CompetitorA", signal_type="made_up", summary="x", tool_context=ctx,
        )


# --- voc_synthesis / voc_writer --------------------------------------------------


def test_load_reddit_history_computes_deterministic_counts():
    run_id = _make_run()
    prop = seed_default_property()
    service.record_reddit_mention(
        run_id=run_id, subreddit="r/saas", permalink="https://reddit.com/1", post_title="p1",
        context_quote="q", sentiment="positive", mention_trigger="t", competing_alternatives=["Alt1"],
    )
    service.record_reddit_mention(
        run_id=run_id, subreddit="r/saas", permalink="https://reddit.com/2", post_title="p2",
        context_quote="q", sentiment="negative", mention_trigger="t", competing_alternatives=["Alt1", "Alt2"],
    )
    ctx = FakeToolContext({"property_id": prop["id"]})

    history = voc_synthesis.load_reddit_history(ctx)

    assert history["mention_count"] == 2
    assert history["sentiment_breakdown"] == {"positive": 1, "neutral": 0, "negative": 1}
    assert history["top_alternatives"][0] == {"name": "Alt1", "count": 2}
    assert ctx.state["reddit_history"] == history


def test_load_reddit_history_empty_when_no_mentions():
    prop = seed_default_property("novoc.com", "No VoC Co")
    ctx = FakeToolContext({"property_id": prop["id"]})

    history = voc_synthesis.load_reddit_history(ctx)

    assert history == {
        "mention_count": 0,
        "sentiment_breakdown": {"positive": 0, "neutral": 0, "negative": 0},
        "top_alternatives": [],
        "mentions": [],
    }


def test_write_voc_summary_merges_recurring_themes_with_loaded_history():
    run_id = _make_run()
    prop = seed_default_property()
    service.record_reddit_mention(
        run_id=run_id, subreddit="r/saas", permalink="https://reddit.com/1", post_title="p1",
        context_quote="q", sentiment="positive", mention_trigger="t", competing_alternatives=["Alt1"],
    )
    research_run_id = _make_research_run()
    ctx = FakeToolContext({"property_id": prop["id"], "research_run_id": research_run_id})
    voc_synthesis.load_reddit_history(ctx)

    result = voc_writer.write_voc_summary(recurring_themes=["frequently recommended as a free alternative"], tool_context=ctx)

    assert result["status"] == "created"
    summary = service.get_latest_voc_summary(prop["id"])
    assert summary["id"] == result["voc_summary_id"]
    assert summary["mention_count"] == 1
    assert summary["recurring_themes"] == ["frequently recommended as a free alternative"]


# --- positioning_context / positioning_writer -----------------------------------


def test_load_grounding_context_combines_icps_signals_and_voc():
    research_run_id = _make_research_run()
    prop = seed_default_property()
    icp_id = service.create_icp(source_run_id=research_run_id, segment_name="Seg1", description="d", pain_points=[])
    service.create_persona(
        icp_id=icp_id, name="P1", role_title="R", goals=[], pain_points=[], source_run_id=research_run_id
    )
    service.create_competitive_signal(
        source_run_id=research_run_id, competitor_name="CompetitorA", signal_type="self_positioning", summary="s"
    )
    service.create_voc_summary(
        source_run_id=research_run_id, mention_count=1,
        sentiment_breakdown={"positive": 1, "neutral": 0, "negative": 0},
        top_alternatives=[], recurring_themes=["theme"],
    )
    ctx = FakeToolContext({"property_id": prop["id"]})

    context = positioning_context.load_grounding_context(ctx)

    assert len(context["icps"]) == 1
    assert len(context["icps"][0]["personas"]) == 1
    assert len(context["competitive_signals"]) == 1
    assert context["voice_of_customer"]["mention_count"] == 1
    assert ctx.state["grounding_context"] == context


def test_load_grounding_context_voc_none_when_no_summary_yet():
    research_run_id = _make_research_run()
    prop = seed_default_property()
    service.create_icp(source_run_id=research_run_id, segment_name="Seg1", description="d", pain_points=[])
    ctx = FakeToolContext({"property_id": prop["id"]})

    context = positioning_context.load_grounding_context(ctx)

    assert context["voice_of_customer"] is None


def test_write_positioning_persists_using_state_injected_change_log_id():
    research_run_id = _make_research_run()
    prop = seed_default_property()
    service.create_icp(source_run_id=research_run_id, segment_name="Seg1", description="d", pain_points=[])
    mark = service.get_latest_change_log_id(prop["id"])

    positioning_run_id = _make_positioning_run()
    ctx = FakeToolContext({"positioning_run_id": positioning_run_id, "generated_at_change_log_id": mark})

    result = positioning_writer.write_positioning(
        value_proposition="We help teams do X.",
        differentiation_points=[{"point": "Only we do Y", "evidence": "CompetitorA has no Y"}],
        messaging_pillars=[{"pillar": "Speed", "description": "Fast", "evidence": "ICP pain point"}],
        tool_context=ctx,
    )

    assert result["status"] == "created"
    current = service.get_current_positioning(prop["id"])
    assert current["id"] == result["positioning_id"]
    assert current["value_proposition"] == "We help teams do X."
    assert current["generated_at_change_log_id"] == mark
    assert current["is_stale"] is False


def test_write_positioning_not_exposed_generated_at_change_log_id_as_llm_param():
    """The staleness anchor is read from session state, not accepted as a
    caller-supplied argument — confirms the tool signature can't be used to
    smuggle a fabricated anchor in, matching positioning_writer.py's docstring."""
    params = inspect.signature(positioning_writer.write_positioning).parameters
    assert "generated_at_change_log_id" not in params
