from unittest.mock import patch

from open_aeo.audit.engines import search_api


def _item(link: str, snippet: str = "") -> dict:
    return {"link": link, "title": "title", "snippet": snippet}


def test_skips_everything_without_any_key():
    with patch.object(search_api, "GOOGLE_CSE_API_KEY", ""), patch.object(search_api, "GOOGLE_CSE_CX", ""):
        results = search_api.run_checks("Acme", "acme.com")
    assert all(r.skipped for r in results.values())


def test_knowledge_panel_works_without_cx_but_rest_need_cx():
    with (
        patch.object(search_api, "GOOGLE_CSE_API_KEY", "fake-key"),
        patch.object(search_api, "GOOGLE_CSE_CX", ""),
        patch.object(search_api, "_kg_search", return_value=[]),
    ):
        results = search_api.run_checks("Acme", "acme.com")

    assert not results["knowledge_panel_presence"].skipped
    for cid in search_api.CHECK_IDS:
        if cid != "knowledge_panel_presence":
            assert results[cid].skipped
            assert "GOOGLE_CSE_CX" in results[cid].skip_reason


def test_knowledge_panel_matches_on_domain_verified_url():
    elements = [
        {"result": {"name": "Acme Corp", "url": "https://acme.com", "@type": ["Organization"]}, "resultScore": 500}
    ]
    with (
        patch.object(search_api, "GOOGLE_CSE_API_KEY", "fake-key"),
        patch.object(search_api, "_kg_search", return_value=elements),
    ):
        result = search_api._score_knowledge_panel("Acme Corp", "acme.com")
    assert result.raw_value is True
    assert result.evidence["domain_verified"] is True


def test_knowledge_panel_no_match_returns_false_not_skip():
    with patch.object(search_api, "_kg_search", return_value=[]):
        result = search_api._score_knowledge_panel("Acme Corp", "acme.com")
    assert not result.skipped
    assert result.raw_value is False


def test_knowledge_panel_skips_on_api_failure():
    with patch.object(search_api, "_kg_search", return_value=None):
        result = search_api._score_knowledge_panel("Acme Corp", "acme.com")
    assert result.skipped


def test_run_checks_computes_all_seven_with_mocked_searches():
    def fake_cse_search(query, date_restrict=None, num=10, purpose=""):
        # directory_query and review_query both OR in g2.com (it's a directory and a
        # review platform), so a single g2.com item legitimately satisfies both.
        if "stackoverflow.com" in query:
            return [_item("https://stackoverflow.com/questions/1", "Acme discussion")]
        if "g2.com" in query:
            return [_item("https://www.g2.com/products/acme", "Acme rated 4.5 out of 5 stars")]
        if "techcrunch.com" in query:
            return [_item("https://techcrunch.com/2026/acme-raises-funding")]
        if query.startswith('"acme.com"'):
            return [_item("https://someblog.example/post"), _item("https://another.example/post")]
        return []

    with (
        patch.object(search_api, "GOOGLE_CSE_API_KEY", "fake-key"),
        patch.object(search_api, "GOOGLE_CSE_CX", "fake-cx"),
        patch.object(search_api, "_kg_search", return_value=[]),
        patch.object(search_api, "_cse_search", side_effect=fake_cse_search),
    ):
        results = search_api.run_checks("Acme", "acme.com")

    assert set(results.keys()) == set(search_api.CHECK_IDS)
    assert not results["knowledge_panel_presence"].skipped

    directory = results["third_party_directory_presence"]
    assert directory.raw_value == 0.5  # 1 of 2 target directories matched (g2.com)

    forum = results["forum_devcommunity_mentions"]
    assert forum.raw_value is True

    review = results["review_platform_ratings"]
    assert review.evidence["rating_found"] == 4.5
    assert review.evidence["tracked"]["rating_above_4"] is True

    press = results["press_media_mentions"]
    assert press.raw_value is True

    backlink = results["backlink_authority_proxy"]
    assert backlink.raw_value == round(2 / search_api.BACKLINK_DOMAIN_FLOOR, 10)

    diversity = results["third_party_citation_diversity"]
    # g2.com legitimately counts for both "directory" and "review" (it's both), so
    # all 4 source types are found here, not just 3.
    assert set(diversity.evidence["source_types_found"]) == {"directory", "review", "forum", "press"}
    assert diversity.raw_value == 1.0


def test_review_ratings_reports_zero_when_not_listed():
    result = search_api._score_review_ratings([])
    assert not result.skipped
    assert result.raw_value == 0.0
    assert result.evidence["listed"] is False


def test_cse_dependent_checks_skip_on_request_failure():
    with (
        patch.object(search_api, "GOOGLE_CSE_API_KEY", "fake-key"),
        patch.object(search_api, "GOOGLE_CSE_CX", "fake-cx"),
        patch.object(search_api, "_kg_search", return_value=[]),
        patch.object(search_api, "_cse_search", return_value=None),
    ):
        results = search_api.run_checks("Acme", "acme.com")

    assert results["third_party_directory_presence"].skipped
    assert results["forum_devcommunity_mentions"].skipped
    assert results["review_platform_ratings"].skipped
    assert results["press_media_mentions"].skipped
    assert results["backlink_authority_proxy"].skipped
    # citation diversity still computes (all-empty -> 0.0), not a hard failure
    assert not results["third_party_citation_diversity"].skipped
    assert results["third_party_citation_diversity"].raw_value == 0.0
