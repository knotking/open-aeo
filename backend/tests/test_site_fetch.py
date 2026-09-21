"""Regression coverage for the fetch_site_signals extraction out of
technical_scan.py — confirms the shared helper still does exactly what
technical_scan.py's inline version did (see test_agent_tools.py's scan_site tests,
which now patch _site_fetch.requests instead), and that it works standalone for an
arbitrary domain (competitor_research.py's use case).
"""

from unittest.mock import MagicMock, patch

import requests

from open_aeo.agent.tools import _site_fetch


def test_fetch_site_signals_detects_robots_sitemap_and_organization_schema():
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

    with patch.object(_site_fetch.requests, "get", side_effect=fake_get):
        result = _site_fetch.fetch_site_signals("acme.com")

    assert result["domain"] == "acme.com"
    assert result["has_robots_txt"] is True
    assert result["has_sitemap_xml"] is False
    assert result["has_llms_txt"] is False
    assert result["has_organization_schema"] is True
    assert result["has_faq_schema"] is False
    assert result["structured_data_types"] == ["Organization"]


def test_fetch_site_signals_handles_request_failure():
    with patch.object(_site_fetch.requests, "get", side_effect=requests.ConnectionError("boom")):
        result = _site_fetch.fetch_site_signals("doesnotexist.invalid")

    assert result["has_robots_txt"] is False
    assert result["has_sitemap_xml"] is False
    assert result["has_llms_txt"] is False
    assert result["structured_data_types"] == []
    assert result["page_title"] == ""


def test_fetch_site_signals_extracts_content_signals():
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

    with patch.object(_site_fetch.requests, "get", side_effect=fake_get):
        result = _site_fetch.fetch_site_signals("acme.com")

    assert result["page_title"] == "Acme — Widget Automation for Teams"
    assert result["meta_description"] == "Acme helps teams automate widget production."
    assert result["og_description"] == "OG: automate widgets at scale."
    assert "ignored()" not in result["text_excerpt"]
    assert "widget automation platform" in result["text_excerpt"]


def test_fetch_site_signals_no_wikipedia_extract_key():
    """fetch_site_signals is domain-only evidence — the Wikipedia (entity/name)
    lookup stays technical_scan.py's own responsibility, since it only makes sense
    for the company actually being audited, not every competitor domain scanned
    alongside it (see _site_fetch.py's module docstring)."""
    with patch.object(_site_fetch.requests, "get", side_effect=requests.ConnectionError("boom")):
        result = _site_fetch.fetch_site_signals("competitor.com")

    assert "wikipedia_extract" not in result
