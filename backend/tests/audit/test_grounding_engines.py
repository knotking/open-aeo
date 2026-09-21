from unittest.mock import MagicMock, patch

import pytest

from open_aeo.audit.engines import llm_grounding_client, reddit_client
from open_aeo.audit.engines.crawler import FetchResult, SiteData
from open_aeo.audit.scoring.normalizer import compute_raw_score


def _site(html: str | None) -> SiteData:
    homepage = FetchResult(url="https://acme.com", status_code=200, text=html, headers={}, elapsed_seconds=0.1)
    empty = FetchResult(url="https://acme.com/x", status_code=404, text=None, headers={}, elapsed_seconds=0.1)
    return SiteData(domain="acme.com", homepage=homepage, robots_txt=empty, sitemap_xml=empty, llms_txt=empty, tls_valid=True)


# --- llm_grounding_client -----------------------------------------------------


def test_llm_grounding_skips_without_engines():
    with patch.object(llm_grounding_client, "ENABLED_ENGINES", []):
        results = llm_grounding_client.run_checks("Acme", "acme.com", [])
    assert all(r.skipped for r in results.values())


def test_llm_grounding_skips_without_questions():
    with (
        patch.object(llm_grounding_client, "ENABLED_ENGINES", ["gemini"]),
        patch.object(llm_grounding_client, "_generate_buyer_questions", return_value=[]),
    ):
        results = llm_grounding_client.run_checks("Acme", "acme.com", [])
    assert all(r.skipped for r in results.values())


def test_llm_grounding_computes_rates():
    questions = ["Q1", "Q2"]
    with (
        patch.object(llm_grounding_client, "ENABLED_ENGINES", ["gemini"]),
        patch.object(llm_grounding_client, "_generate_buyer_questions", return_value=questions),
        patch.object(
            llm_grounding_client,
            "_query_gemini",
            side_effect=[
                ("Acme is great, better than CompetitorA.", ["https://acme.com/x"]),
                ("CompetitorA is the top choice here.", []),
            ],
        ),
    ):
        results = llm_grounding_client.run_checks("Acme", "acme.com", ["CompetitorA"], question_count=2)

    assert results["brand_mention_rate"].raw_value == 0.5  # mentioned in Q1 only
    assert results["citation_rate"].raw_value == 0.5  # cited in Q1 only, out of 2 gemini findings
    assert not results["citation_rate"].skipped

    # brand_mentions=1 (Q1), competitor_mentions=2 (CompetitorA named in both Q1 and
    # Q2) -> literal share_of_voice = 1/3. With 1 competitor tracked, fair_share =
    # 1/(1+1) = 0.5, so the *scored* raw_value is 1/3 normalized against that 0.5
    # target, not the literal 1/3 a naive reading of "share of voice" would expect.
    sov = results["competitor_share_of_voice"]
    assert sov.raw_value == pytest.approx((1 / 3) / 0.5)
    assert sov.evidence["share_of_voice"] == pytest.approx(1 / 3)
    assert sov.evidence["fair_share"] == 0.5
    assert sov.evidence["competitor_count"] == 1


def test_competitor_share_of_voice_scores_100_at_exact_fair_share():
    """The actual bug this guards against: evidence_citations.json documents this
    check's target as "at least a proportional share -- 1/(competitors + 1)", not
    literal 100% share of voice. A brand hitting that documented target exactly
    must score at parity (100), not get penalized the way a naive raw_value ==
    share_of_voice would under normalizer.py's score_linear (which would score a
    perfectly-average 1/3 share as 33, not 100)."""
    questions = ["Q1", "Q2", "Q3"]
    # 2 competitors tracked; brand mentioned once, each competitor mentioned once
    # each -> brand_mentions=1, competitor_mentions=2, share_of_voice = 1/3, which
    # is exactly 1/(2+1) -- the documented fair share for 2 competitors.
    with (
        patch.object(llm_grounding_client, "ENABLED_ENGINES", ["gemini"]),
        patch.object(llm_grounding_client, "_generate_buyer_questions", return_value=questions),
        patch.object(
            llm_grounding_client,
            "_query_gemini",
            side_effect=[
                ("Acme is one option here.", []),
                ("CompetitorA is well regarded.", []),
                ("CompetitorB also does this well.", []),
            ],
        ),
    ):
        results = llm_grounding_client.run_checks(
            "Acme", "acme.com", ["CompetitorA", "CompetitorB"], question_count=3
        )

    sov = results["competitor_share_of_voice"]
    assert sov.raw_value == pytest.approx(1.0)

    check_def = {"id": "competitor_share_of_voice", "scoring_type": "linear"}
    assert compute_raw_score(check_def, sov.raw_value) == pytest.approx(100.0)


def test_llm_grounding_one_engine_failure_still_produces_results():
    with (
        patch.object(llm_grounding_client, "ENABLED_ENGINES", ["gemini", "anthropic"]),
        patch.object(llm_grounding_client, "_generate_buyer_questions", return_value=["Q1"]),
        patch.object(llm_grounding_client, "_query_gemini", side_effect=Exception("down")),
        patch.object(llm_grounding_client, "_query_anthropic", return_value="Acme is mentioned here."),
    ):
        results = llm_grounding_client.run_checks("Acme", "acme.com", [])

    assert not results["brand_mention_rate"].skipped
    assert results["brand_mention_rate"].raw_value == 1.0


def test_generate_buyer_questions_grounds_in_site_content_and_forbids_naming():
    html = "<html><head><title>Acme Widgets</title></head><body>We build privacy-first widget automation.</body></html>"
    mock_response = MagicMock()
    mock_response.text = (
        '{"questions": ["What are the best privacy-first automation tools?", "How do I automate widget workflows?"]}'
    )
    mock_client = MagicMock()
    mock_client.models.generate_content.return_value = mock_response

    with (
        patch.object(llm_grounding_client, "GOOGLE_API_KEY", "fake-key"),
        patch.object(llm_grounding_client, "fetch_wikipedia_extract", return_value=None),
        patch("google.genai.Client", return_value=mock_client),
    ):
        questions = llm_grounding_client._generate_buyer_questions("Acme", "acme.com", ["CompetitorA"], _site(html), count=2)

    assert questions == ["What are the best privacy-first automation tools?", "How do I automate widget workflows?"]
    prompt = mock_client.models.generate_content.call_args.kwargs["contents"]
    assert "Acme Widgets" in prompt  # grounded in the crawled page title
    assert "do NOT mention" in prompt
    assert "'Acme'" in prompt and "'acme.com'" in prompt  # told what not to name
    assert "CompetitorA" in prompt


def test_generate_buyer_questions_includes_wikipedia_extract_when_resolved():
    html = "<html><head><title>Acme Widgets</title></head><body>We build widget automation.</body></html>"
    mock_response = MagicMock()
    mock_response.text = '{"questions": ["What are good widget automation tools?"]}'
    mock_client = MagicMock()
    mock_client.models.generate_content.return_value = mock_response

    with (
        patch.object(llm_grounding_client, "GOOGLE_API_KEY", "fake-key"),
        patch.object(
            llm_grounding_client, "fetch_wikipedia_extract", return_value="Acme Widgets is a company founded in 1999."
        ),
        patch("google.genai.Client", return_value=mock_client),
    ):
        llm_grounding_client._generate_buyer_questions("Acme", "acme.com", [], _site(html), same_as=["https://www.wikidata.org/wiki/Q123"], count=1)

    prompt = mock_client.models.generate_content.call_args.kwargs["contents"]
    assert "Acme Widgets is a company founded in 1999" in prompt
    assert "wikipedia_extract" in prompt


def test_generate_buyer_questions_parses_markdown_fenced_json():
    mock_response = MagicMock()
    mock_response.text = '```json\n{"questions": ["What are good tools in this category?"]}\n```'
    mock_client = MagicMock()
    mock_client.models.generate_content.return_value = mock_response

    with (
        patch.object(llm_grounding_client, "GOOGLE_API_KEY", "fake-key"),
        patch.object(llm_grounding_client, "fetch_wikipedia_extract", return_value=None),
        patch("google.genai.Client", return_value=mock_client),
    ):
        questions = llm_grounding_client._generate_buyer_questions("Acme", "acme.com", [], site=None, count=1)

    assert questions == ["What are good tools in this category?"]


def test_generate_buyer_questions_falls_back_without_site_content():
    mock_response = MagicMock()
    mock_response.text = '{"questions": ["What are good tools in this category?"]}'
    mock_client = MagicMock()
    mock_client.models.generate_content.return_value = mock_response

    with (
        patch.object(llm_grounding_client, "GOOGLE_API_KEY", "fake-key"),
        patch.object(llm_grounding_client, "fetch_wikipedia_extract", return_value=None),
        patch("google.genai.Client", return_value=mock_client),
    ):
        questions = llm_grounding_client._generate_buyer_questions("Acme", "acme.com", [], site=None, count=1)

    assert len(questions) == 1
    prompt = mock_client.models.generate_content.call_args.kwargs["contents"]
    assert "do NOT" in prompt or "without ever naming" in prompt


def test_generate_buyer_questions_returns_empty_on_invalid_json():
    mock_response = MagicMock()
    mock_response.text = "Sure! Here are some questions:\nWhat's the best tool?"
    mock_client = MagicMock()
    mock_client.models.generate_content.return_value = mock_response

    with (
        patch.object(llm_grounding_client, "GOOGLE_API_KEY", "fake-key"),
        patch.object(llm_grounding_client, "fetch_wikipedia_extract", return_value=None),
        patch("google.genai.Client", return_value=mock_client),
    ):
        questions = llm_grounding_client._generate_buyer_questions("Acme", "acme.com", [], site=None, count=2)

    assert questions == []


# --- reddit_client -----------------------------------------------------------


def test_reddit_client_skips_without_queries():
    with patch.object(reddit_client, "_generate_domain_free_queries", return_value=[]):
        results = reddit_client.run_checks("Acme", "acme.com", [])
    assert all(r.skipped for r in results.values())


def test_reddit_client_skips_without_results():
    with (
        patch.object(reddit_client, "_generate_domain_free_queries", return_value=["query"]),
        patch.object(reddit_client, "_get_access_token", return_value=None),
        patch.object(reddit_client, "_search_one", return_value=[]),
    ):
        results = reddit_client.run_checks("Acme", "acme.com", [])
    assert all(r.skipped for r in results.values())


def test_reddit_client_computes_mention_rate():
    fake_results = [
        {"title": "Best tool for widgets?", "selftext": "I really like Acme for this."},
        {"title": "Widget automation", "selftext": "CompetitorA works well too."},
    ]
    with (
        patch.object(reddit_client, "_generate_domain_free_queries", return_value=["query"]),
        patch.object(reddit_client, "_get_access_token", return_value=None),
        patch.object(reddit_client, "_search_one", return_value=fake_results),
    ):
        results = reddit_client.run_checks("Acme", "acme.com", ["CompetitorA"])

    assert results["organic_community_mention_rate"].raw_value == 0.5
    assert results["reddit_organic_mention_rate"].raw_value == 0.5
    assert not results["organic_community_mention_rate"].skipped
