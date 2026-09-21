"""Backs Crawlability's js_render_content_parity and Technical Performance's
mobile_responsiveness — the only two checks that genuinely need a headless browser
rather than a raw HTTP fetch, hence the last engine in stub.py to become real.

Runs Playwright's *sync* API inside a dedicated worker thread via
concurrent.futures.ThreadPoolExecutor rather than calling it directly. This matters:
execute_audit() is invoked synchronously from open_aeo.agent.run's
_run_aeo_audit_async, which is itself driven by asyncio.run() — that thread has an
active event loop for the whole duration of the audit. Playwright's sync API detects
a running loop in the *calling* thread and refuses to start ("It looks like you are
using Playwright Sync API inside the asyncio loop"), regardless of whether the call
happens to be awaited. Running it in a fresh thread sidesteps that entirely, since a
ThreadPoolExecutor worker has no event loop of its own — the standard, documented
workaround for using Playwright's sync API from inside an async application.

mobile_responsiveness measures horizontal overflow at a mobile viewport (a real,
structural signal: does the page require horizontal scrolling on a phone-sized
screen) rather than producing an actual screenshot image — this project has no image
storage, so the check's evidence_type ("screenshot" in config) is satisfied
qualitatively (the actual layout signal a screenshot would be used to judge) rather
than literally.
"""

import concurrent.futures

from bs4 import BeautifulSoup

from open_aeo.audit.engines.base import CheckResult
from open_aeo.audit.engines.crawler import SiteData

RENDER_TIMEOUT_MS = 15000
THREAD_TIMEOUT_SECONDS = 30
DESKTOP_VIEWPORT = {"width": 1280, "height": 800}
MOBILE_VIEWPORT = {"width": 375, "height": 667}
MOBILE_OVERFLOW_TOLERANCE_PX = 5  # subpixel/scrollbar rounding slack

CHECK_IDS = ["js_render_content_parity", "mobile_responsiveness"]


def _visible_text(html: str | None) -> str:
    if not html:
        return ""
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    return soup.get_text(separator=" ", strip=True)


def _render(url: str) -> dict | None:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            desktop = browser.new_page(viewport=DESKTOP_VIEWPORT)
            desktop.goto(url, timeout=RENDER_TIMEOUT_MS, wait_until="networkidle")
            rendered_text = desktop.inner_text("body")
            desktop.close()

            mobile = browser.new_page(viewport=MOBILE_VIEWPORT)
            mobile.goto(url, timeout=RENDER_TIMEOUT_MS, wait_until="networkidle")
            scroll_width = mobile.evaluate("document.documentElement.scrollWidth")
            client_width = mobile.evaluate("document.documentElement.clientWidth")
            mobile.close()
        finally:
            browser.close()

    return {"rendered_text": rendered_text, "scroll_width": scroll_width, "client_width": client_width}


def _render_in_thread(url: str) -> dict | None:
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(_render, url)
        try:
            return future.result(timeout=THREAD_TIMEOUT_SECONDS)
        except Exception:  # noqa: BLE001 - browser crash/timeout shouldn't fail the whole audit
            return None


def run_checks(site: SiteData) -> dict[str, CheckResult]:
    if not site.homepage.ok or not site.homepage.text:
        return {cid: CheckResult.skip(cid, "homepage fetch failed") for cid in CHECK_IDS}

    rendered = _render_in_thread(site.homepage.url)
    if rendered is None:
        return {cid: CheckResult.skip(cid, "headless render failed") for cid in CHECK_IDS}

    raw_text = _visible_text(site.homepage.text)
    raw_len, rendered_len = len(raw_text), len(rendered["rendered_text"])
    parity = 1.0 if raw_len >= rendered_len else (raw_len / rendered_len if rendered_len else 0.0)

    scroll_width, client_width = rendered["scroll_width"], rendered["client_width"]
    overflow_px = max(0, scroll_width - client_width)
    no_overflow = overflow_px <= MOBILE_OVERFLOW_TOLERANCE_PX

    return {
        "js_render_content_parity": CheckResult(
            check_id="js_render_content_parity",
            raw_value=parity,
            evidence={"raw_html_chars": raw_len, "rendered_chars": rendered_len},
            confidence=0.85,
        ),
        "mobile_responsiveness": CheckResult(
            check_id="mobile_responsiveness",
            raw_value=no_overflow,
            evidence={"scroll_width": scroll_width, "client_width": client_width, "overflow_px": overflow_px},
            confidence=0.8,
        ),
    }
