from unittest.mock import MagicMock, patch

from open_aeo.audit.engines import crawler

# --- pure helpers ----------------------------------------------------------------


def test_normalize_url_strips_trailing_slash_and_lowercases_host():
    assert crawler._normalize_url("https://Acme.com/foo/") == "https://acme.com/foo"
    assert crawler._normalize_url("https://acme.com") == "https://acme.com/"
    assert crawler._normalize_url("https://acme.com/") == "https://acme.com/"


def test_is_same_site_ignores_www_and_scheme():
    assert crawler._is_same_site("https://www.acme.com/page", "acme.com")
    assert crawler._is_same_site("http://acme.com/page", "www.acme.com")
    assert not crawler._is_same_site("https://other.com/page", "acme.com")


def test_extract_links_filters_non_http_and_binary():
    html = """
    <a href="/about">About</a>
    <a href="mailto:hi@acme.com">Mail</a>
    <a href="#section">Anchor</a>
    <a href="/logo.png">Logo</a>
    <a href="https://acme.com/blog">Blog</a>
    """
    links = crawler._extract_links(html, "https://acme.com")
    assert links == {"https://acme.com/about", "https://acme.com/blog"}


def test_extract_dates_ignores_bare_years():
    html = '<time datetime="2026">Copyright</time><time datetime="2026-03-15">Published</time>'
    assert crawler._extract_dates(html) == ["2026-03-15"]


def test_parse_date_handles_iso_and_rejects_garbage():
    assert crawler._parse_date("2026-03-15") is not None
    assert crawler._parse_date("2026-03-15T10:00:00Z") is not None
    assert crawler._parse_date("not-a-date") is None
    assert crawler._parse_date("2026") is None


# --- sitemap parsing ---------------------------------------------------------------


def test_parse_sitemap_urls_from_plain_urlset():
    xml = b"""<?xml version="1.0"?>
    <urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
        <url><loc>https://acme.com/</loc></url>
        <url><loc>https://acme.com/about</loc></url>
    </urlset>"""

    def fake_get(url, timeout=None, headers=None):
        resp = MagicMock(status_code=200, content=xml)
        return resp

    with patch.object(crawler.requests, "get", side_effect=fake_get):
        urls = crawler._parse_sitemap_urls("acme.com")
    assert urls == {"https://acme.com/", "https://acme.com/about"}


def test_parse_sitemap_urls_follows_sitemap_index():
    index_xml = b"""<?xml version="1.0"?>
    <sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
        <sitemap><loc>https://acme.com/sitemap-posts.xml</loc></sitemap>
    </sitemapindex>"""
    posts_xml = b"""<?xml version="1.0"?>
    <urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
        <url><loc>https://acme.com/blog/post-1</loc></url>
    </urlset>"""

    def fake_get(url, timeout=None, headers=None):
        if url == "https://acme.com/sitemap.xml":
            return MagicMock(status_code=200, content=index_xml)
        if url == "https://acme.com/sitemap-posts.xml":
            return MagicMock(status_code=200, content=posts_xml)
        return MagicMock(status_code=404, content=b"")

    with patch.object(crawler.requests, "get", side_effect=fake_get):
        urls = crawler._parse_sitemap_urls("acme.com")
    assert urls == {"https://acme.com/blog/post-1"}


def test_parse_sitemap_urls_returns_empty_on_404():
    with patch.object(crawler.requests, "get", return_value=MagicMock(status_code=404, content=b"")):
        assert crawler._parse_sitemap_urls("acme.com") == set()


# --- full crawl + scoring, mocked over a small fake site --------------------------

PAGE_HTML = {
    "https://acme.com": (
        '<html><body><a href="/about">About</a><a href="/blog">Blog</a>'
        '<a href="https://external.com/page">Ext</a></body></html>'
    ),
    "https://acme.com/about": '<html><body><a href="/">Home</a></body></html>',
    "https://acme.com/blog": (
        '<html><body><a href="/blog/post-1">P1</a><a href="/blog/post-2">P2</a></body></html>'
    ),
    "https://acme.com/blog/post-1": '<html><body><time datetime="2026-01-01">Jan 1</time>Post 1</body></html>',
    "https://acme.com/blog/post-2": '<html><body><time datetime="2026-02-01">Feb 1</time>Post 2</body></html>',
}

SITEMAP_XML = b"""<?xml version="1.0"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
<url><loc>https://acme.com/</loc></url>
<url><loc>https://acme.com/about</loc></url>
<url><loc>https://acme.com/blog</loc></url>
<url><loc>https://acme.com/blog/post-1</loc></url>
<url><loc>https://acme.com/blog/post-2</loc></url>
<url><loc>https://acme.com/orphan-page</loc></url>
</urlset>"""


def _fake_get(url, timeout=None, headers=None, allow_redirects=True):
    if url == "https://acme.com/sitemap.xml":
        return MagicMock(status_code=200, content=SITEMAP_XML)
    if url in PAGE_HTML:
        return MagicMock(status_code=200, text=PAGE_HTML[url], headers={"content-type": "text/html"}, history=[])
    return MagicMock(status_code=404, text="", headers={"content-type": "text/html"}, history=[])


def _fake_head(url, timeout=None, headers=None, allow_redirects=True):
    return MagicMock(status_code=200)


def test_crawl_site_graph_discovers_all_linked_pages():
    with patch.object(crawler.requests, "get", side_effect=_fake_get):
        graph = crawler.crawl_site_graph("acme.com", 10)

    assert set(graph.pages.keys()) == set(PAGE_HTML.keys())
    assert graph.pages["https://acme.com"].depth == 0
    assert graph.pages["https://acme.com/about"].depth == 1
    assert graph.pages["https://acme.com/blog/post-1"].depth == 2
    assert "https://external.com/page" in graph.external_links_sample
    assert len(graph.sitemap_urls) == 6


def test_crawl_site_graph_respects_page_budget():
    with patch.object(crawler.requests, "get", side_effect=_fake_get):
        graph = crawler.crawl_site_graph("acme.com", 2)

    assert len(graph.pages) == 2
    assert len(graph.discovered_uncrawled) > 0


def test_run_multipage_checks_end_to_end():
    with (
        patch.object(crawler.requests, "get", side_effect=_fake_get),
        patch.object(crawler.requests, "head", side_effect=_fake_head),
    ):
        graph = crawler.crawl_site_graph("acme.com", 10)
        results = crawler.run_multipage_checks(graph)

    assert results["sitemap_coverage"].raw_value == 1.0  # all 5 crawled pages are in the sitemap
    assert results["http_status_health"].raw_value == 0
    assert results["redirect_chain_length"].raw_value == 1.0
    # only "/orphan-page" is in the sitemap but never discovered via links
    assert results["orphan_page_detection"].raw_value == 1
    assert "https://acme.com/orphan-page" in results["orphan_page_detection"].evidence["orphaned_sample"]
    assert results["click_depth_to_key_pages"].raw_value == 1.0
    assert results["structured_content_export"].raw_value is False
    # only 2 distinct dated pages found -> below the 3-date minimum to assess cadence
    assert results["publishing_cadence"].skipped
    assert not results["broken_link_rate"].skipped
    assert results["broken_link_rate"].raw_value == 1.0


def test_orphan_detection_excludes_budget_limited_discovered_pages():
    """A page found as a link but not fetched due to page budget shouldn't count as
    an orphan — only pages neither crawled nor discovered via any link should."""
    with patch.object(crawler.requests, "get", side_effect=_fake_get):
        graph = crawler.crawl_site_graph("acme.com", 3)  # budget cuts off before blog/post-1, post-2
    results = crawler.run_multipage_checks(graph)
    orphan_result = results["orphan_page_detection"]
    # post-1/post-2 were discovered (linked from /blog) but not crawled due to budget
    # -> still "reachable", not orphaned. Only the truly unlinked page counts.
    assert orphan_result.raw_value == 1
    assert "https://acme.com/blog/post-1" not in orphan_result.evidence["orphaned_sample"]


def test_run_multipage_checks_skips_sitemap_dependent_checks_without_sitemap():
    def fake_get_no_sitemap(url, timeout=None, headers=None, allow_redirects=True):
        if url == "https://acme.com/sitemap.xml":
            return MagicMock(status_code=404, content=b"")
        return _fake_get(url, timeout, headers, allow_redirects)

    with patch.object(crawler.requests, "get", side_effect=fake_get_no_sitemap):
        graph = crawler.crawl_site_graph("acme.com", 10)
    results = crawler.run_multipage_checks(graph)
    assert results["sitemap_coverage"].skipped
    assert results["orphan_page_detection"].skipped
