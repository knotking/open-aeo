from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from open_aeo.audit.engines import embedding_similarity, entity_extractor, github_client, performance_analyzer
from open_aeo.audit.engines.crawler import FetchResult, SiteData

# --- github_client -------------------------------------------------------------


def _fetch_result(url: str, text: str | None) -> FetchResult:
    return FetchResult(url=url, status_code=200 if text is not None else None, text=text, headers={}, elapsed_seconds=0.1)


def test_github_client_reports_zero_when_no_org_found():
    with patch.object(github_client, "_find_org", return_value=None):
        results = github_client.run_checks("Acme", "acme.com")
    result = results["developer_community_presence"]
    assert not result.skipped
    assert result.raw_value == 0.0
    assert result.evidence["matched"] is False


def test_github_client_computes_activity_completeness():
    org = {"login": "acme", "public_repos": 12}
    recent_push = datetime.now(timezone.utc) - timedelta(days=5)
    with (
        patch.object(github_client, "_find_org", return_value=org),
        patch.object(github_client, "_repo_activity", return_value=(500, recent_push)),
    ):
        results = github_client.run_checks("Acme", "acme.com")
    result = results["developer_community_presence"]
    assert not result.skipped
    assert result.raw_value == 1.0  # org_found + has_stars + recently_active all true
    assert result.evidence["total_stars_sampled"] == 500


def test_github_client_partial_activity_scores_partial_completeness():
    org = {"login": "acme", "public_repos": 1}
    stale_push = datetime.now(timezone.utc) - timedelta(days=800)
    with (
        patch.object(github_client, "_find_org", return_value=org),
        patch.object(github_client, "_repo_activity", return_value=(0, stale_push)),
    ):
        results = github_client.run_checks("Acme", "acme.com")
    result = results["developer_community_presence"]
    # org_found true, has_stars false, recently_active false -> 1/3
    assert round(result.raw_value, 3) == round(1 / 3, 3)


# --- performance_analyzer -------------------------------------------------------


def test_performance_analyzer_skips_without_key():
    with patch.object(performance_analyzer, "GOOGLE_PAGESPEED_API_KEY", ""):
        results = performance_analyzer.run_checks("acme.com")
    assert all(r.skipped for r in results.values())
    assert "GOOGLE_PAGESPEED_API_KEY" in results["core_web_vitals"].skip_reason


def test_performance_analyzer_skips_on_fetch_failure():
    with (
        patch.object(performance_analyzer, "GOOGLE_PAGESPEED_API_KEY", "fake-key"),
        patch.object(performance_analyzer, "_fetch", return_value=None),
    ):
        results = performance_analyzer.run_checks("acme.com")
    assert all(r.skipped for r in results.values())


def test_performance_analyzer_computes_field_data_ratio():
    data = {
        "loadingExperience": {
            "metrics": {
                "LARGEST_CONTENTFUL_PAINT_MS": {"category": "FAST"},
                "INTERACTION_TO_NEXT_PAINT": {"category": "FAST"},
                "CUMULATIVE_LAYOUT_SHIFT_SCORE": {"category": "SLOW"},
            }
        },
        # Lighthouse renamed this audit from "render-blocking-resources" to
        # "render-blocking-insight" (confirmed live) — this is the current key.
        "lighthouseResult": {"audits": {"render-blocking-insight": {"score": 0.75, "details": {"items": [1, 2]}}}},
    }
    with (
        patch.object(performance_analyzer, "GOOGLE_PAGESPEED_API_KEY", "fake-key"),
        patch.object(performance_analyzer, "_fetch", return_value=data),
    ):
        results = performance_analyzer.run_checks("acme.com")

    cwv = results["core_web_vitals"]
    assert not cwv.skipped
    assert round(cwv.raw_value, 3) == round(2 / 3, 3)
    assert cwv.evidence["source"] == "page_field_data"

    rbr = results["render_blocking_resources"]
    assert not rbr.skipped
    assert rbr.raw_value == 0.75
    assert rbr.evidence["blocking_resource_count"] == 2


def test_render_blocking_falls_back_to_legacy_audit_key():
    data = {"lighthouseResult": {"audits": {"render-blocking-resources": {"score": 0.5, "details": {"items": []}}}}}
    with (
        patch.object(performance_analyzer, "GOOGLE_PAGESPEED_API_KEY", "fake-key"),
        patch.object(performance_analyzer, "_fetch", return_value=data),
    ):
        results = performance_analyzer.run_checks("acme.com")
    assert results["render_blocking_resources"].raw_value == 0.5


def test_performance_analyzer_falls_back_to_lab_data_when_no_field_data():
    data = {
        "lighthouseResult": {
            "audits": {
                "largest-contentful-paint": {"score": 0.8},
                "cumulative-layout-shift": {"score": 0.6},
                "total-blocking-time": {"score": 1.0},
            }
        }
    }
    with (
        patch.object(performance_analyzer, "GOOGLE_PAGESPEED_API_KEY", "fake-key"),
        patch.object(performance_analyzer, "_fetch", return_value=data),
    ):
        results = performance_analyzer.run_checks("acme.com")
    cwv = results["core_web_vitals"]
    assert not cwv.skipped
    assert round(cwv.raw_value, 3) == round((0.8 + 0.6 + 1.0) / 3, 3)
    assert cwv.evidence["source"] == "lab_data_fallback"
    assert results["render_blocking_resources"].skipped


# --- embedding_similarity --------------------------------------------------------


def _site_with_homepage(text: str | None, extra_pages: dict[str, str | None] | None = None) -> SiteData:
    extra = {path: _fetch_result(f"https://acme.com{path}", t) for path, t in (extra_pages or {}).items()}
    return SiteData(
        domain="acme.com",
        homepage=_fetch_result("https://acme.com", text),
        robots_txt=_fetch_result("https://acme.com/robots.txt", None),
        sitemap_xml=_fetch_result("https://acme.com/sitemap.xml", None),
        llms_txt=_fetch_result("https://acme.com/llms.txt", None),
        tls_valid=True,
        extra_pages=extra,
    )


def test_embedding_similarity_skips_without_key():
    site = _site_with_homepage("<p>Some content.</p>")
    with patch.object(embedding_similarity, "GOOGLE_API_KEY", ""):
        results = embedding_similarity.run_checks(site)
    assert all(r.skipped for r in results.values())


def test_answer_conciseness_skips_without_homepage_text():
    site = _site_with_homepage(None)
    with patch.object(embedding_similarity, "GOOGLE_API_KEY", "fake-key"):
        results = embedding_similarity.run_checks(site)
    assert results["answer_conciseness"].skipped


def test_answer_conciseness_counts_self_contained_sentences():
    html = "<p>" + " ".join(f"This is standalone claim number {i} about widgets." for i in range(5)) + "</p>"
    site = _site_with_homepage(html)

    def fake_embed(texts):
        # Return the same vector for isolated & contextual calls so every sentence
        # looks perfectly self-contained (cosine similarity == 1.0).
        return [[1.0, 0.0] for _ in texts]

    with (
        patch.object(embedding_similarity, "GOOGLE_API_KEY", "fake-key"),
        patch.object(embedding_similarity, "_embed_batch", side_effect=fake_embed),
    ):
        results = embedding_similarity.run_checks(site)

    result = results["answer_conciseness"]
    assert not result.skipped
    assert result.evidence["extractable_count"] == result.evidence["sentences_examined"]
    assert result.raw_value == 1.0


def test_content_originality_skips_with_fewer_than_two_pages():
    site = _site_with_homepage("<p>" + "word " * 30 + "</p>", extra_pages={})
    with patch.object(embedding_similarity, "GOOGLE_API_KEY", "fake-key"):
        results = embedding_similarity.run_checks(site)
    assert results["content_originality"].skipped


def test_content_originality_flags_cross_page_duplicates():
    paragraph = "This exact paragraph about our product appears verbatim on both pages here today. " * 2
    site = _site_with_homepage(f"<p>{paragraph}</p>", extra_pages={"/about": f"<p>{paragraph}</p>"})

    def fake_embed(texts):
        # Identical vector for every paragraph -> every cross-page pair looks like a duplicate.
        return [[1.0, 0.0] for _ in texts]

    with (
        patch.object(embedding_similarity, "GOOGLE_API_KEY", "fake-key"),
        patch.object(embedding_similarity, "_embed_batch", side_effect=fake_embed),
    ):
        results = embedding_similarity.run_checks(site)

    result = results["content_originality"]
    assert not result.skipped
    assert result.raw_value == 0.0  # every paragraph flagged as a near-duplicate
    assert result.evidence["near_duplicate_paragraphs"] == result.evidence["paragraphs_examined"]


# --- entity_extractor -------------------------------------------------------------


def test_entity_extractor_skips_when_model_unavailable():
    site = _site_with_homepage("<p>Acme Corp builds widgets.</p>")
    with patch.object(entity_extractor, "_get_nlp", side_effect=OSError("model not found")):
        results = entity_extractor.run_checks(site, "Acme Corp")
    assert all(r.skipped for r in results.values())
    assert results["topical_coverage_breadth"].skip_reason == "spaCy model not available"


def test_entity_extractor_skips_with_no_content():
    site = _site_with_homepage(None)
    results = entity_extractor.run_checks(site, "Acme Corp")
    assert all(r.skipped for r in results.values())


def test_entity_extractor_computes_real_checks_end_to_end():
    homepage = (
        "<html><body><p>Acme Corp builds cloud infrastructure for developers in Seattle. "
        "Acme Corp also partners with Contoso Ltd and Fabrikam Inc on joint ventures. "
        "Acme Corp Contoso Ltd Fabrikam Inc Seattle cloud infrastructure developers products platforms "
        "services solutions engineering teams customers partners integrations security compliance reliability "
        "scalability performance analytics dashboards monitoring observability automation workflows pipelines.</p>"
        '<a href="/about">About Acme Corp</a></body></html>'
    )
    about = (
        "<html><body><p>Acme Corp was founded to serve developers in Seattle with reliable cloud infrastructure. "
        "Acme Corp Acme Corp Seattle cloud infrastructure.</p>"
        '<a href="/">Home</a></body></html>'
    )
    site = _site_with_homepage(homepage, extra_pages={"/about": about})

    results = entity_extractor.run_checks(site, "Acme Corp")

    breadth = results["topical_coverage_breadth"]
    assert not breadth.skipped
    assert 0.0 < breadth.raw_value <= 1.0

    consistency = results["brand_name_consistency"]
    assert not consistency.skipped
    assert consistency.raw_value > 0.0

    cross_linking = results["contextual_cross_linking"]
    assert not cross_linking.skipped
    assert cross_linking.raw_value == 1.0  # homepage and /about share topics and link to each other
