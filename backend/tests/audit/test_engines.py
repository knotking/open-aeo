import json
from unittest.mock import MagicMock, patch

import pytest
import requests

from open_aeo.audit.engines import crawler, heuristic, html_parser, llm_classifier, schema_parser
from open_aeo.audit.engines.crawler import FetchResult, SiteData


def _fetch_result(url="https://acme.com", status=200, text="", headers=None):
    return FetchResult(url=url, status_code=status, text=text, headers=headers or {}, elapsed_seconds=0.2)


def _empty_fetch(url="https://acme.com/missing"):
    return FetchResult(url=url, status_code=404, text=None, headers={}, elapsed_seconds=0.1)


# --- crawler --------------------------------------------------------------------


def test_fetch_site_data_populates_all_resources():
    def fake_get(url, timeout=None, headers=None):
        resp = MagicMock()
        if url.endswith("/robots.txt"):
            resp.status_code, resp.text = 200, "User-agent: *\nAllow: /"
        elif url.endswith("/sitemap.xml"):
            resp.status_code, resp.text = 404, ""
        elif url.endswith("/llms.txt"):
            resp.status_code, resp.text = 200, "# Acme\nAcme does widgets."
        elif url.rstrip("/") in ("https://acme.com/about", "https://acme.com/contact", "https://acme.com/privacy"):
            resp.status_code, resp.text = 200, "<html><body>page</body></html>"
        else:
            resp.status_code, resp.text = 200, "<html><body>home</body></html>"
        resp.headers = {}
        return resp

    with (
        patch.object(crawler.requests, "get", side_effect=fake_get),
        patch.object(crawler, "_check_tls", return_value=True),
    ):
        site = crawler.fetch_site_data("acme.com")

    assert site.domain == "acme.com"
    assert site.homepage.ok
    assert site.robots_txt.ok
    assert not site.sitemap_xml.ok
    assert site.llms_txt.ok
    assert site.tls_valid is True
    assert set(site.extra_pages.keys()) == {"/about", "/contact", "/privacy"}


def test_crawler_run_checks_basic_facts():
    site = SiteData(
        domain="acme.com",
        homepage=_fetch_result(text="<html></html>"),
        robots_txt=_fetch_result(text="User-agent: *\nAllow: /"),
        sitemap_xml=_empty_fetch(),
        llms_txt=_fetch_result(text="# Acme"),
        tls_valid=True,
    )
    with patch.object(crawler, "_fetch", return_value=_empty_fetch()):
        results = crawler.run_checks(site)

    assert results["robots_txt_validity"].raw_value is True
    assert results["sitemap_xml_presence_validity"].raw_value is False
    assert results["llms_txt_presence"].raw_value is True
    assert results["https_certificate_validity"].raw_value is True
    assert results["rss_json_feed_availability"].raw_value is False


def test_crawler_sameas_cross_verification():
    site = SiteData(
        domain="acme.com",
        homepage=_fetch_result(text="<html></html>"),
        robots_txt=_fetch_result(text=""),
        sitemap_xml=_empty_fetch(),
        llms_txt=_empty_fetch(),
        tls_valid=True,
    )

    def fake_fetch(url, purpose=""):
        return _fetch_result(url=url, status=200) if "good" in url else _empty_fetch(url)

    with patch.object(crawler, "_fetch", side_effect=fake_fetch):
        results = crawler.run_checks(site, sameas_urls=["https://good.com/a", "https://bad.com/b"])

    assert results["sameas_cross_verification"].raw_value == 0.5


def test_crawler_sameas_cross_verification_skips_when_no_urls():
    site = SiteData(
        domain="acme.com",
        homepage=_fetch_result(text="<html></html>"),
        robots_txt=_fetch_result(text=""),
        sitemap_xml=_empty_fetch(),
        llms_txt=_empty_fetch(),
        tls_valid=True,
    )
    results = crawler.run_checks(site, sameas_urls=[])
    assert results["sameas_cross_verification"].skipped is True


# --- schema_parser ----------------------------------------------------------------


def _html_with_jsonld(*blocks):
    scripts = "".join(
        f'<script type="application/ld+json">{json.dumps(b)}</script>' for b in blocks
    )
    return f"<html><head>{scripts}</head><body></body></html>"


def test_schema_parser_organization_and_sameas():
    org = {
        "@type": "Organization",
        "name": "Acme",
        "url": "https://acme.com",
        "logo": "https://acme.com/logo.png",
        "sameAs": ["https://linkedin.com/acme", "https://twitter.com/acme"],
    }
    site = SiteData(
        domain="acme.com",
        homepage=_fetch_result(text=_html_with_jsonld(org)),
        robots_txt=_empty_fetch(),
        sitemap_xml=_empty_fetch(),
        llms_txt=_empty_fetch(),
        tls_valid=True,
    )

    results, same_as = schema_parser.run_checks(site)

    assert results["organization_schema"].raw_value == 1.0
    assert same_as == ["https://linkedin.com/acme", "https://twitter.com/acme"]
    assert results["sameas_completeness"].raw_value == pytest.approx(2 / 3)


def test_schema_parser_date_modified_accuracy_requires_genuine_change():
    article = {
        "@type": "Article",
        "headline": "H",
        "author": {"name": "A"},
        "datePublished": "2024-01-01T00:00:00Z",
        "dateModified": "2024-06-01T00:00:00Z",
    }
    site = SiteData(
        domain="acme.com",
        homepage=_fetch_result(text=_html_with_jsonld(article)),
        robots_txt=_empty_fetch(),
        sitemap_xml=_empty_fetch(),
        llms_txt=_empty_fetch(),
        tls_valid=True,
    )
    results, _ = schema_parser.run_checks(site)
    assert results["date_modified_accuracy"].raw_value is True

    article["dateModified"] = article["datePublished"]  # never actually updated
    site.homepage = _fetch_result(text=_html_with_jsonld(article))
    results, _ = schema_parser.run_checks(site)
    assert results["date_modified_accuracy"].raw_value is False


def test_schema_parser_detects_invalid_jsonld():
    html = (
        '<html><head><script type="application/ld+json">{not valid json</script>'
        "</head><body></body></html>"
    )
    site = SiteData(
        domain="acme.com",
        homepage=_fetch_result(text=html),
        robots_txt=_empty_fetch(),
        sitemap_xml=_empty_fetch(),
        llms_txt=_empty_fetch(),
        tls_valid=True,
    )

    results, _ = schema_parser.run_checks(site)
    assert results["structured_data_validity"].raw_value == 1
    assert results["organization_schema"].raw_value == 0.0


def test_schema_parser_faqpage_with_entities():
    faq = {
        "@type": "FAQPage",
        "mainEntity": [
            {"@type": "Question", "name": "Q1", "acceptedAnswer": {"@type": "Answer", "text": "A1"}}
        ],
    }
    site = SiteData(
        domain="acme.com",
        homepage=_fetch_result(text=_html_with_jsonld(faq)),
        robots_txt=_empty_fetch(),
        sitemap_xml=_empty_fetch(),
        llms_txt=_empty_fetch(),
        tls_valid=True,
    )
    results, _ = schema_parser.run_checks(site)
    assert results["faqpage_schema"].raw_value == 1.0


# --- html_parser --------------------------------------------------------------------


def test_html_parser_question_headers_and_faq():
    html = """
    <html><body>
    <h2>What is Acme?</h2>
    <h2>How does it work?</h2>
    <h2>Why choose us?</h2>
    <h2>Our Team</h2>
    </body></html>
    """
    site = SiteData(
        domain="acme.com",
        homepage=_fetch_result(text=html),
        robots_txt=_empty_fetch(),
        sitemap_xml=_empty_fetch(),
        llms_txt=_empty_fetch(),
        tls_valid=True,
    )
    results = html_parser.run_checks(site)
    assert results["question_formatted_headers"].raw_value == pytest.approx(3 / 4)
    assert results["faq_block_presence"].raw_value is True


def test_html_parser_multimedia_and_anchors():
    html = """
    <html><body>
    <img src="a.png" alt="A widget">
    <img src="b.png">
    <a href="/x">Pricing plans</a>
    <a href="/y">click here</a>
    </body></html>
    """
    site = SiteData(
        domain="acme.com",
        homepage=_fetch_result(text=html),
        robots_txt=_empty_fetch(),
        sitemap_xml=_empty_fetch(),
        llms_txt=_empty_fetch(),
        tls_valid=True,
    )
    results = html_parser.run_checks(site)
    assert results["multimedia_support"].raw_value == 0.5
    assert results["anchor_text_descriptiveness"].raw_value == 0.5


def test_html_parser_skips_everything_when_homepage_fetch_failed():
    site = SiteData(
        domain="acme.com",
        homepage=_empty_fetch(),
        robots_txt=_empty_fetch(),
        sitemap_xml=_empty_fetch(),
        llms_txt=_empty_fetch(),
        tls_valid=True,
    )
    results = html_parser.run_checks(site)
    assert all(r.skipped for r in results.values())
    assert len(results) == 15


def test_html_parser_about_team_depth_needs_extra_page():
    site = SiteData(
        domain="acme.com",
        homepage=_fetch_result(text="<html><body></body></html>"),
        robots_txt=_empty_fetch(),
        sitemap_xml=_empty_fetch(),
        llms_txt=_empty_fetch(),
        tls_valid=True,
        extra_pages={},
    )
    results = html_parser.run_checks(site)
    assert results["about_team_page_depth"].skipped is True

    site.extra_pages["/about"] = _fetch_result(
        text='<html><body><div class="team-member">A</div><div class="team-member">B</div></body></html>'
    )
    results = html_parser.run_checks(site)
    assert results["about_team_page_depth"].raw_value is True


def test_html_parser_tldr_summary_presence_skips_short_pages():
    site = SiteData(
        domain="acme.com",
        homepage=_fetch_result(text="<html><body>Just a short homepage.</body></html>"),
        robots_txt=_empty_fetch(),
        sitemap_xml=_empty_fetch(),
        llms_txt=_empty_fetch(),
        tls_valid=True,
    )
    results = html_parser.run_checks(site)
    assert results["tldr_summary_presence"].skipped is True


def test_html_parser_tldr_summary_presence_on_long_content():
    long_body = " ".join(["word"] * 900)
    html_without_summary = f"<html><body><p>{long_body}</p></body></html>"
    html_with_summary = f'<html><body><div class="tldr">Summary here</div><p>{long_body}</p></body></html>'

    site = SiteData(
        domain="acme.com",
        homepage=_fetch_result(text=html_without_summary),
        robots_txt=_empty_fetch(),
        sitemap_xml=_empty_fetch(),
        llms_txt=_empty_fetch(),
        tls_valid=True,
    )
    assert html_parser.run_checks(site)["tldr_summary_presence"].raw_value is False

    site.homepage = _fetch_result(text=html_with_summary)
    assert html_parser.run_checks(site)["tldr_summary_presence"].raw_value is True


def test_html_parser_editorial_fact_check_disclosure():
    site = SiteData(
        domain="acme.com",
        homepage=_fetch_result(text="<html><body>No disclosure here.</body></html>"),
        robots_txt=_empty_fetch(),
        sitemap_xml=_empty_fetch(),
        llms_txt=_empty_fetch(),
        tls_valid=True,
    )
    assert html_parser.run_checks(site)["editorial_fact_check_disclosure"].raw_value is False

    site.homepage = _fetch_result(text="<html><body>See our editorial policy for details.</body></html>")
    assert html_parser.run_checks(site)["editorial_fact_check_disclosure"].raw_value is True


# --- heuristic -------------------------------------------------------------------


def test_heuristic_ai_crawler_allowlist_detects_block():
    robots = "User-agent: GPTBot\nDisallow: /\n\nUser-agent: *\nAllow: /"
    site = SiteData(
        domain="acme.com",
        homepage=_fetch_result(text="<html><body>Some readable text here.</body></html>"),
        robots_txt=_fetch_result(text=robots),
        sitemap_xml=_empty_fetch(),
        llms_txt=_empty_fetch(),
        tls_valid=True,
    )
    results = heuristic.run_checks(site)
    assert results["ai_crawler_allowlist"].raw_value == pytest.approx(3 / 4)
    assert "GPTBot" in results["ai_crawler_allowlist"].evidence["blocked_bots"]


def test_heuristic_ai_crawler_allowlist_no_robots_means_allowed():
    site = SiteData(
        domain="acme.com",
        homepage=_fetch_result(text="<html><body>text</body></html>"),
        robots_txt=_empty_fetch(),
        sitemap_xml=_empty_fetch(),
        llms_txt=_empty_fetch(),
        tls_valid=True,
    )
    results = heuristic.run_checks(site)
    assert results["ai_crawler_allowlist"].raw_value == 1.0


def test_heuristic_readability_scores_real_text():
    text = "This is a simple sentence. It uses short words. Easy to read for everyone."
    site = SiteData(
        domain="acme.com",
        homepage=_fetch_result(text=f"<html><body>{text}</body></html>"),
        robots_txt=_empty_fetch(),
        sitemap_xml=_empty_fetch(),
        llms_txt=_empty_fetch(),
        tls_valid=True,
    )
    results = heuristic.run_checks(site)
    assert results["readability"].raw_value > 60  # simple text should score reasonably easy


# --- llm_classifier ----------------------------------------------------------------


def test_llm_classifier_skips_without_api_key():
    site = SiteData(
        domain="acme.com",
        homepage=_fetch_result(text="<html><body>text</body></html>"),
        robots_txt=_empty_fetch(),
        sitemap_xml=_empty_fetch(),
        llms_txt=_empty_fetch(),
        tls_valid=True,
    )
    with patch.object(llm_classifier, "GOOGLE_API_KEY", ""):
        results = llm_classifier.run_checks(site)
    assert results["direct_answer_opening"].skipped is True
    assert results["definition_clarity"].skipped is True


def test_llm_classifier_parses_response():
    site = SiteData(
        domain="acme.com",
        homepage=_fetch_result(text="<html><body>Acme is a widget automation platform.</body></html>"),
        robots_txt=_empty_fetch(),
        sitemap_xml=_empty_fetch(),
        llms_txt=_empty_fetch(),
        tls_valid=True,
    )

    mock_response = MagicMock()
    mock_response.text = '{"direct_answer_opening": true, "definition_clarity": false}'
    mock_client = MagicMock()
    mock_client.models.generate_content.return_value = mock_response

    with (
        patch.object(llm_classifier, "GOOGLE_API_KEY", "fake-key"),
        patch("google.genai.Client", return_value=mock_client),
    ):
        results = llm_classifier.run_checks(site)

    assert results["direct_answer_opening"].raw_value is True
    assert results["definition_clarity"].raw_value is False


def test_llm_classifier_full_tier_skips_without_api_key():
    site = SiteData(
        domain="acme.com",
        homepage=_fetch_result(text="<html><body>text</body></html>"),
        robots_txt=_empty_fetch(),
        sitemap_xml=_empty_fetch(),
        llms_txt=_empty_fetch(),
        tls_valid=True,
    )
    with patch.object(llm_classifier, "GOOGLE_API_KEY", ""):
        results = llm_classifier.run_full_tier_content_checks(site)
    assert all(r.skipped for r in results.values())
    assert set(results.keys()) == set(llm_classifier.FULL_TIER_CONTENT_CHECK_IDS)


def test_llm_classifier_full_tier_parses_response():
    site = SiteData(
        domain="acme.com",
        homepage=_fetch_result(text="<html><body>Acme is a widget automation platform.</body></html>"),
        robots_txt=_empty_fetch(),
        sitemap_xml=_empty_fetch(),
        llms_txt=_empty_fetch(),
        tls_valid=True,
    )
    parsed = {
        "content_licensing_clarity": {"present": True},
        "query_intent_coverage_breadth": {"distinct_subintents": 6, "examples": ["a", "b"]},
        "content_depth_vs_complexity": {"appropriateness_score": 80},
        "original_data_examples": {"major_claims_count": 4, "backed_claims_count": 2},
        "verifiable_reviews_testimonials": {"has_testimonials": True, "sourced": False},
        "stale_content_detection": {"stale_references_count": 2, "examples": ["old stat"]},
    }
    mock_response = MagicMock()
    mock_response.text = json.dumps(parsed)
    mock_client = MagicMock()
    mock_client.models.generate_content.return_value = mock_response

    with (
        patch.object(llm_classifier, "GOOGLE_API_KEY", "fake-key"),
        patch("google.genai.Client", return_value=mock_client),
    ):
        results = llm_classifier.run_full_tier_content_checks(site)

    assert results["content_licensing_clarity"].raw_value is True
    # distinct_subintents(6) / QUERY_INTENT_TARGET(3) capped at 1.0
    assert results["query_intent_coverage_breadth"].raw_value == 1.0
    assert results["content_depth_vs_complexity"].raw_value == 0.8
    assert results["original_data_examples"].raw_value == 0.5  # 2/4
    # has_testimonials True but sourced False -> overall False (must be both)
    assert results["verifiable_reviews_testimonials"].raw_value is False
    assert results["stale_content_detection"].raw_value == 2


def test_llm_classifier_full_tier_skips_on_llm_failure():
    site = SiteData(
        domain="acme.com",
        homepage=_fetch_result(text="<html><body>content</body></html>"),
        robots_txt=_empty_fetch(),
        sitemap_xml=_empty_fetch(),
        llms_txt=_empty_fetch(),
        tls_valid=True,
    )
    with (
        patch.object(llm_classifier, "GOOGLE_API_KEY", "fake-key"),
        patch.object(llm_classifier, "_call_gemini_json", return_value=None),
    ):
        results = llm_classifier.run_full_tier_content_checks(site)
    assert all(r.skipped for r in results.values())


def test_reddit_sentiment_skips_without_mentions():
    with patch.object(llm_classifier, "GOOGLE_API_KEY", "fake-key"):
        result = llm_classifier.run_reddit_sentiment_check(None)
    assert result.skipped
    result_empty = llm_classifier.run_reddit_sentiment_check([])
    assert result_empty.skipped


def test_reddit_sentiment_skips_without_api_key():
    with patch.object(llm_classifier, "GOOGLE_API_KEY", ""):
        result = llm_classifier.run_reddit_sentiment_check([{"title": "x", "selftext": "y"}])
    assert result.skipped


def test_reddit_sentiment_computes_score():
    mentions = [{"title": "Great product", "selftext": "Loved using it every day."}]
    with (
        patch.object(llm_classifier, "GOOGLE_API_KEY", "fake-key"),
        patch.object(llm_classifier, "_call_gemini_json", return_value={"sentiment_score": 85}),
    ):
        result = llm_classifier.run_reddit_sentiment_check(mentions)
    assert not result.skipped
    assert result.raw_value == 0.85
    assert result.evidence["mentions_analyzed"] == 1
