from unittest.mock import MagicMock, patch

from open_aeo.agent.tools import competitor_research


class FakeState(dict):
    """Minimal stand-in for ADK's ToolContext.state (dict-like) — same shape as
    test_agent_tools.py's own, kept local so this file doesn't depend on another
    test module's internals."""


class FakeToolContext:
    def __init__(self, state: dict):
        self.state = FakeState(state)


def _homepage_fake_get(url, timeout=None, headers=None):
    """Fakes a homepage/robots/sitemap/llms fetch (the shape _site_fetch.py's _get
    calls with): 404 for robots/sitemap/llms, a minimal real homepage otherwise."""
    resp = MagicMock()
    if url.endswith("/robots.txt") or url.endswith("/sitemap.xml") or url.endswith("/llms.txt"):
        resp.status_code = 404
    else:
        resp.status_code = 200
        resp.text = (
            "<html><head><title>CompetitorA — All-in-one platform</title>"
            '<meta name="description" content="The all-in-one alternative.">'
            "</head><body>Welcome</body></html>"
        )
    return resp


def _dispatching_fake_get(cse_get):
    """competitor_research.py and _site_fetch.py both call `requests.get(...)` on
    the same shared `requests` module object, so patching it once needs a single
    dispatcher: CSE calls pass `params`, plain site-fetch calls don't."""

    def fake_get(url, params=None, timeout=None, headers=None):
        if params is not None:
            return cse_get(url, params=params, timeout=timeout)
        return _homepage_fake_get(url, timeout=timeout, headers=headers)

    return fake_get


def test_research_competitor_skips_when_cse_not_configured():
    ctx = FakeToolContext({"company_name": "Acme Inc"})

    with (
        patch.object(competitor_research, "GOOGLE_CSE_API_KEY", ""),
        patch.object(competitor_research, "GOOGLE_CSE_CX", ""),
    ):
        result = competitor_research.research_competitor("CompetitorA", ctx)

    assert result == {
        "competitor_name": "CompetitorA",
        "skipped": True,
        "skip_reason": "no GOOGLE_CSE_API_KEY/GOOGLE_CSE_CX configured",
    }


def test_research_competitor_resolves_domain_and_gathers_self_positioning_and_comparison():
    ctx = FakeToolContext({"company_name": "Acme Inc"})

    def fake_cse_get(url, params=None, timeout=None):
        resp = MagicMock()
        resp.status_code = 200
        if "official site" in params["q"]:
            resp.json.return_value = {"items": [{"link": "https://competitora.com/about"}]}
        else:
            resp.json.return_value = {"items": [{"link": "https://blog.example.com/acme-vs-competitora"}]}
        return resp

    with (
        patch.object(competitor_research, "GOOGLE_CSE_API_KEY", "fake-key"),
        patch.object(competitor_research, "GOOGLE_CSE_CX", "fake-cx"),
        patch.object(competitor_research.requests, "get", side_effect=_dispatching_fake_get(fake_cse_get)),
    ):
        result = competitor_research.research_competitor("CompetitorA", ctx)

    assert result["skipped"] is False
    assert result["resolved_domain"] == "competitora.com"
    assert result["self_positioning"] == {
        "domain": "competitora.com",
        "page_title": "CompetitorA — All-in-one platform",
        "meta_description": "The all-in-one alternative.",
        "og_description": "",
    }
    assert result["comparison_urls"] == ["https://blog.example.com/acme-vs-competitora"]


def test_research_competitor_no_confident_domain_match_leaves_self_positioning_none():
    ctx = FakeToolContext({"company_name": "Acme Inc"})

    def fake_cse_get(url, params=None, timeout=None):
        resp = MagicMock()
        resp.status_code = 200
        resp.json.return_value = {"items": []}
        return resp

    with (
        patch.object(competitor_research, "GOOGLE_CSE_API_KEY", "fake-key"),
        patch.object(competitor_research, "GOOGLE_CSE_CX", "fake-cx"),
        patch.object(competitor_research.requests, "get", side_effect=_dispatching_fake_get(fake_cse_get)),
    ):
        result = competitor_research.research_competitor("ObscureCompetitor", ctx)

    assert result["skipped"] is False
    assert result["resolved_domain"] is None
    assert result["self_positioning"] is None
    assert result["comparison_urls"] == []


def test_research_competitor_handles_cse_request_failure_gracefully():
    ctx = FakeToolContext({"company_name": "Acme Inc"})

    with (
        patch.object(competitor_research, "GOOGLE_CSE_API_KEY", "fake-key"),
        patch.object(competitor_research, "GOOGLE_CSE_CX", "fake-cx"),
        patch.object(
            competitor_research.requests, "get", side_effect=competitor_research.requests.RequestException("boom")
        ),
    ):
        result = competitor_research.research_competitor("CompetitorA", ctx)

    assert result["skipped"] is False
    assert result["resolved_domain"] is None
    assert result["self_positioning"] is None
    assert result["comparison_urls"] == []
