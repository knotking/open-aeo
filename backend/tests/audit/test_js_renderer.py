from unittest.mock import patch

from open_aeo.audit.engines import js_renderer
from open_aeo.audit.engines.crawler import FetchResult, SiteData


def _site(html: str | None, status: int = 200) -> SiteData:
    homepage = FetchResult(url="https://acme.com", status_code=status, text=html, headers={}, elapsed_seconds=0.1)
    empty = FetchResult(url="https://acme.com/x", status_code=404, text=None, headers={}, elapsed_seconds=0.1)
    return SiteData(domain="acme.com", homepage=homepage, robots_txt=empty, sitemap_xml=empty, llms_txt=empty, tls_valid=True)


def test_skips_when_homepage_fetch_failed():
    site = _site(None, status=None)
    results = js_renderer.run_checks(site)
    assert all(r.skipped for r in results.values())
    assert results["js_render_content_parity"].skip_reason == "homepage fetch failed"


def test_skips_when_render_fails():
    site = _site("<html><body>Some content here.</body></html>")
    with patch.object(js_renderer, "_render_in_thread", return_value=None):
        results = js_renderer.run_checks(site)
    assert all(r.skipped for r in results.values())
    assert results["js_render_content_parity"].skip_reason == "headless render failed"


def test_content_parity_when_rendered_matches_raw():
    site = _site("<html><body>Hello world, this is the raw content.</body></html>")
    rendered = {"rendered_text": "Hello world, this is the raw content.", "scroll_width": 1280, "client_width": 1280}
    with patch.object(js_renderer, "_render_in_thread", return_value=rendered):
        results = js_renderer.run_checks(site)
    assert results["js_render_content_parity"].raw_value == 1.0


def test_content_parity_ratio_when_rendered_has_much_more_content():
    site = _site("<html><body>Short.</body></html>")  # 6 chars visible
    rendered = {"rendered_text": "x" * 60, "scroll_width": 1280, "client_width": 1280}  # 10x more content post-JS
    with patch.object(js_renderer, "_render_in_thread", return_value=rendered):
        results = js_renderer.run_checks(site)
    result = results["js_render_content_parity"]
    assert not result.skipped
    assert round(result.raw_value, 2) == round(6 / 60, 2)


def test_mobile_responsiveness_detects_horizontal_overflow():
    site = _site("<html><body>content</body></html>")
    rendered = {"rendered_text": "content", "scroll_width": 900, "client_width": 375}
    with patch.object(js_renderer, "_render_in_thread", return_value=rendered):
        results = js_renderer.run_checks(site)
    result = results["mobile_responsiveness"]
    assert not result.skipped
    assert result.raw_value is False
    assert result.evidence["overflow_px"] == 525


def test_mobile_responsiveness_passes_within_tolerance():
    site = _site("<html><body>content</body></html>")
    rendered = {"rendered_text": "content", "scroll_width": 378, "client_width": 375}  # 3px, within tolerance
    with patch.object(js_renderer, "_render_in_thread", return_value=rendered):
        results = js_renderer.run_checks(site)
    assert results["mobile_responsiveness"].raw_value is True


def test_render_in_thread_isolates_playwright_from_running_event_loop():
    """The whole reason _render_in_thread exists: it must work even when called
    synchronously from inside a thread that has an active asyncio event loop (the
    real shape of open_aeo.agent.run._run_aeo_audit_async's call into execute_audit).
    Mocks _render itself (no real browser launch in the unit suite) but exercises the
    actual ThreadPoolExecutor plumbing around it."""
    import asyncio

    async def call_from_loop():
        with patch.object(js_renderer, "_render", return_value={"rendered_text": "x", "scroll_width": 100, "client_width": 100}):
            return js_renderer._render_in_thread("https://acme.com")

    result = asyncio.run(call_from_loop())
    assert result == {"rendered_text": "x", "scroll_width": 100, "client_width": 100}
