"""Fetches the raw site data every other Fast-tier engine analyzes, plus the checks
that are themselves simple presence/validity facts about that raw data.

One real HTTP round trip per resource — every other engine (html_parser, schema_parser,
heuristic) operates on the SiteData this module returns rather than re-fetching.
"""

import re
import ssl
import time
from collections import deque
from dataclasses import dataclass, field
from datetime import date, datetime
from urllib.parse import urljoin, urlparse
from xml.etree import ElementTree

import requests
from bs4 import BeautifulSoup

from open_aeo import evidence_log
from open_aeo.audit.engines.base import CheckResult

TIMEOUT_SECONDS = 8
USER_AGENT = "OpenAeoAuditBot/0.1 (AEO audit framework)"

# Fetched opportunistically at "fast" mode scope (up to 5 pages) to answer checks that
# need more than the homepage (About/Team, Contact, Privacy). Quick mode (homepage
# only) simply won't find these paths and those checks score as not-found rather than
# erroring — see html_parser.py.
EXTRA_PAGE_PATHS = ["/about", "/contact", "/privacy"]


@dataclass
class FetchResult:
    url: str
    status_code: int | None
    text: str | None
    headers: dict
    elapsed_seconds: float | None
    error: str | None = None

    @property
    def ok(self) -> bool:
        return self.status_code is not None and 200 <= self.status_code < 300


@dataclass
class SiteData:
    domain: str
    homepage: FetchResult
    robots_txt: FetchResult
    sitemap_xml: FetchResult
    llms_txt: FetchResult
    tls_valid: bool
    extra_pages: dict[str, FetchResult] = field(default_factory=dict)


def _fetch(url: str, purpose: str = "crawl") -> FetchResult:
    start = time.monotonic()
    try:
        resp = requests.get(url, timeout=TIMEOUT_SECONDS, headers={"User-Agent": USER_AGENT})
        elapsed = time.monotonic() - start
        evidence_log.record(url, purpose, f"HTTP {resp.status_code}")
        return FetchResult(
            url=url,
            status_code=resp.status_code,
            text=resp.text if resp.status_code < 400 else None,
            headers=dict(resp.headers),
            elapsed_seconds=elapsed,
        )
    except requests.RequestException as exc:
        evidence_log.record(url, purpose, f"error: {exc}")
        return FetchResult(
            url=url, status_code=None, text=None, headers={}, elapsed_seconds=None, error=str(exc)
        )


def _check_tls(domain: str) -> bool:
    try:
        ctx = ssl.create_default_context()
        with ctx.wrap_socket(__import__("socket").socket(), server_hostname=domain) as s:
            s.settimeout(TIMEOUT_SECONDS)
            s.connect((domain, 443))
        return True
    except Exception:
        return False


def fetch_site_data(domain: str, include_extra_pages: bool = True) -> SiteData:
    base = f"https://{domain}"
    homepage = _fetch(base, "homepage fetch")
    robots_txt = _fetch(urljoin(base + "/", "robots.txt"), "checked robots.txt for crawl directives")
    sitemap_xml = _fetch(urljoin(base + "/", "sitemap.xml"), "checked sitemap.xml presence/validity")
    llms_txt = _fetch(urljoin(base + "/", "llms.txt"), "checked llms.txt presence")
    tls_valid = _check_tls(domain)

    extra_pages: dict[str, FetchResult] = {}
    if include_extra_pages:
        for path in EXTRA_PAGE_PATHS:
            extra_pages[path] = _fetch(urljoin(base + "/", path.lstrip("/")), f"opportunistic fetch of {path}")

    return SiteData(
        domain=domain,
        homepage=homepage,
        robots_txt=robots_txt,
        sitemap_xml=sitemap_xml,
        llms_txt=llms_txt,
        tls_valid=tls_valid,
        extra_pages=extra_pages,
    )


def run_checks(site: SiteData, sameas_urls: list[str] | None = None) -> dict[str, CheckResult]:
    """Runs every check owned by the crawler engine. `sameas_urls` is optional
    evidence handed in by schema_parser (sameas_cross_verification needs to know
    which URLs to resolve, which only schema_parser can extract) — orchestrated by
    the caller, not fetched independently here.
    """
    results: dict[str, CheckResult] = {}

    results["robots_txt_validity"] = CheckResult(
        check_id="robots_txt_validity",
        raw_value=site.robots_txt.ok,
        evidence={"status_code": site.robots_txt.status_code, "url": site.robots_txt.url},
    )

    results["sitemap_xml_presence_validity"] = CheckResult(
        check_id="sitemap_xml_presence_validity",
        raw_value=site.sitemap_xml.ok and bool(site.sitemap_xml.text and site.sitemap_xml.text.strip()),
        evidence={"status_code": site.sitemap_xml.status_code, "url": site.sitemap_xml.url},
    )

    results["llms_txt_presence"] = CheckResult(
        check_id="llms_txt_presence",
        raw_value=site.llms_txt.ok,
        evidence={"status_code": site.llms_txt.status_code, "url": site.llms_txt.url},
    )

    # No dedicated feed-discovery crawl in this pass — checks common conventional
    # paths only. A real implementation would also parse <link rel="alternate"> from
    # the homepage; left as a known gap rather than silently claiming more than this
    # does.
    feed_candidates = ["/feed", "/rss.xml", "/feed.json", "/atom.xml"]
    feed_found = False
    for path in feed_candidates:
        result = _fetch(urljoin(f"https://{site.domain}/", path.lstrip("/")), f"checked for a feed at {path}")
        if result.ok:
            feed_found = True
            break
    results["rss_json_feed_availability"] = CheckResult(
        check_id="rss_json_feed_availability", raw_value=feed_found, evidence={"checked_paths": feed_candidates}
    )

    results["https_certificate_validity"] = CheckResult(
        check_id="https_certificate_validity",
        raw_value=site.tls_valid,
        evidence={"domain": site.domain},
    )
    results["https_tls_grade"] = CheckResult(
        check_id="https_tls_grade",
        raw_value=site.tls_valid,  # coarse pass/fail; a real TLS-grading integration is a further improvement
        evidence={"domain": site.domain, "note": "coarse handshake check, not a full TLS grade"},
    )

    results["page_weight_load_time"] = CheckResult(
        check_id="page_weight_load_time",
        raw_value=site.homepage.elapsed_seconds,
        evidence={
            "elapsed_seconds": site.homepage.elapsed_seconds,
            "byte_size": len(site.homepage.text) if site.homepage.text else 0,
        },
    )

    if sameas_urls is not None:
        if not sameas_urls:
            results["sameas_cross_verification"] = CheckResult.skip(
                "sameas_cross_verification", "no sameAs URLs found to verify"
            )
        else:
            resolved = 0
            details = []
            for url in sameas_urls:
                r = _fetch(url, "resolved a sameAs URL declared in the site's own schema")
                details.append({"url": url, "status_code": r.status_code})
                if r.ok:
                    resolved += 1
            results["sameas_cross_verification"] = CheckResult(
                check_id="sameas_cross_verification",
                raw_value=resolved / len(sameas_urls),
                evidence={"resolved": resolved, "total": len(sameas_urls), "details": details},
            )

    return results


# --- Multi-page crawl orchestration ---------------------------------------------
#
# A genuine URL frontier / page-budget / link-graph crawl, separate from
# fetch_site_data's opportunistic 3-extra-page fetch above (which exists to answer
# single-page-lookup checks like about_team_page_depth, not to build a link graph).
# Some re-fetching of the homepage between the two is an accepted inefficiency in
# exchange for keeping the two crawl systems independent and simple.
#
# A mode's configured max_pages (up to 500 for "deep") is a budget ceiling, not a
# promise — MULTI_PAGE_SAFETY_CAP additionally bounds actual work done, since this is
# a synchronous, one-request-at-a-time crawler and 500 sequential requests would make
# a single audit run take many minutes. Documented here rather than silently
# under-delivering against what the config claims.

MULTI_PAGE_SAFETY_CAP = 40
DISCOVERY_TRACK_CAP = MULTI_PAGE_SAFETY_CAP * 5
EXTERNAL_LINK_TRACK_CAP = 30
LINK_CHECK_SAMPLE_CAP = 20
KEY_PAGE_CLICK_DEPTH_TARGET = 3
PUBLISHING_CADENCE_MAX_GAP_DAYS = 90
SITEMAP_URL_CAP = 300
SITEMAP_INDEX_FETCH_CAP = 5
ORPHAN_SAMPLE_CAP = 200
API_EXPORT_PATHS = ["/api", "/api/v1", "/graphql", "/wp-json", "/.well-known/ai-plugin.json", "/openapi.json", "/swagger.json"]
BINARY_EXTENSIONS = {".pdf", ".jpg", ".jpeg", ".png", ".gif", ".svg", ".zip", ".mp4", ".mp3", ".css", ".js", ".woff", ".woff2", ".ico", ".xml"}

DATE_JSONLD_RE = re.compile(r'"date(?:Published|Modified)"\s*:\s*"([^"]+)"')


@dataclass
class PageInfo:
    status_code: int | None
    redirect_hops: int
    depth: int
    error: str | None = None
    dates: list[str] = field(default_factory=list)


@dataclass
class CrawlGraph:
    domain: str
    pages: dict[str, PageInfo] = field(default_factory=dict)
    sitemap_urls: set[str] = field(default_factory=set)
    discovered_uncrawled: set[str] = field(default_factory=set)
    external_links_sample: set[str] = field(default_factory=set)


def _normalize_url(url: str) -> str:
    parsed = urlparse(url)
    path = parsed.path.rstrip("/") or "/"
    return f"{parsed.scheme}://{parsed.netloc.lower()}{path}"


def _registrable_domain(netloc: str) -> str:
    host = netloc.lower().split(":")[0]
    return host[4:] if host.startswith("www.") else host


def _is_same_site(url: str, domain: str) -> bool:
    try:
        netloc = urlparse(url).netloc
    except ValueError:
        return False
    return bool(netloc) and _registrable_domain(netloc) == _registrable_domain(domain)


def _extract_links(html: str, base_url: str) -> set[str]:
    soup = BeautifulSoup(html, "html.parser")
    links = set()
    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        if not href or href.startswith(("mailto:", "tel:", "javascript:", "#")):
            continue
        resolved = urljoin(base_url, href)
        parsed = urlparse(resolved)
        if parsed.scheme not in ("http", "https"):
            continue
        if any(parsed.path.lower().endswith(ext) for ext in BINARY_EXTENSIONS):
            continue
        links.add(resolved)
    return links


def _extract_dates(html: str) -> list[str]:
    dates = DATE_JSONLD_RE.findall(html)
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup.find_all("time"):
        dt = tag.get("datetime")
        # A bare "2026"-style year (common in copyright footers) isn't a real
        # publish/modified date — require at least a YYYY-MM-DD shape before
        # treating it as a date candidate. _parse_date would reject it either way,
        # but filtering here keeps the evidence free of copyright-year noise.
        if dt and len(dt) >= 8 and "-" in dt:
            dates.append(dt)
    return dates


def _parse_date(value: str) -> date | None:
    try:
        return datetime.fromisoformat(value.strip().replace("Z", "+00:00")).date()
    except (ValueError, TypeError, AttributeError):
        return None


def _fetch_page(url: str) -> tuple[int | None, int, str | None, str | None]:
    """Returns (status_code, redirect_hops, html_or_None, error_or_None)."""
    try:
        resp = requests.get(url, timeout=TIMEOUT_SECONDS, headers={"User-Agent": USER_AGENT}, allow_redirects=True)
        html = resp.text if resp.status_code < 400 and "html" in resp.headers.get("content-type", "") else None
        evidence_log.record(url, "multi-page site crawl", f"HTTP {resp.status_code}")
        return resp.status_code, len(resp.history), html, None
    except requests.RequestException as exc:
        evidence_log.record(url, "multi-page site crawl", f"error: {exc}")
        return None, 0, None, str(exc)


def _check_link_ok(url: str) -> bool:
    try:
        resp = requests.head(url, timeout=TIMEOUT_SECONDS, headers={"User-Agent": USER_AGENT}, allow_redirects=True)
        if resp.status_code == 405:  # some servers don't support HEAD
            resp = requests.get(url, timeout=TIMEOUT_SECONDS, headers={"User-Agent": USER_AGENT}, allow_redirects=True, stream=True)
        return resp.status_code < 400
    except requests.RequestException:
        return False


def _parse_sitemap_urls(domain: str) -> set[str]:
    urls: set[str] = set()
    to_fetch = [f"https://{domain}/sitemap.xml"]
    fetched = 0
    while to_fetch and fetched < SITEMAP_INDEX_FETCH_CAP and len(urls) < SITEMAP_URL_CAP:
        sitemap_url = to_fetch.pop(0)
        try:
            resp = requests.get(sitemap_url, timeout=TIMEOUT_SECONDS, headers={"User-Agent": USER_AGENT})
            if resp.status_code != 200:
                continue
            root = ElementTree.fromstring(resp.content)
        except (requests.RequestException, ElementTree.ParseError):
            continue
        fetched += 1
        locs = [el.text.strip() for el in root.iter() if el.tag.lower().endswith("loc") and el.text]
        if root.tag.lower().endswith("sitemapindex"):
            to_fetch.extend(locs[:SITEMAP_INDEX_FETCH_CAP])
        else:
            urls.update(locs[: SITEMAP_URL_CAP - len(urls)])
    return urls


def crawl_site_graph(domain: str, max_pages: int) -> CrawlGraph:
    page_budget = max(1, min(max_pages, MULTI_PAGE_SAFETY_CAP))
    base = f"https://{domain}"
    graph = CrawlGraph(domain=domain, sitemap_urls=_parse_sitemap_urls(domain))

    frontier: deque[tuple[str, int]] = deque([(base, 0)])
    seen = {_normalize_url(base)}

    while frontier and len(graph.pages) < page_budget:
        url, depth = frontier.popleft()
        status, hops, html, error = _fetch_page(url)
        graph.pages[url] = PageInfo(
            status_code=status, redirect_hops=hops, depth=depth, error=error,
            dates=_extract_dates(html) if html else [],
        )

        if not html:
            continue
        for link in _extract_links(html, url):
            if _is_same_site(link, domain):
                norm = _normalize_url(link)
                if norm not in seen and len(seen) < DISCOVERY_TRACK_CAP:
                    seen.add(norm)
                    frontier.append((link, depth + 1))
            elif len(graph.external_links_sample) < EXTERNAL_LINK_TRACK_CAP:
                graph.external_links_sample.add(link)

    for url, _ in frontier:
        graph.discovered_uncrawled.add(url)

    return graph


def run_multipage_checks(graph: CrawlGraph) -> dict[str, CheckResult]:
    results: dict[str, CheckResult] = {}
    crawled_ok = {url: info for url, info in graph.pages.items() if info.status_code and info.status_code < 400}

    if not graph.sitemap_urls:
        results["sitemap_coverage"] = CheckResult.skip("sitemap_coverage", "no valid sitemap to check coverage against")
    elif not crawled_ok:
        results["sitemap_coverage"] = CheckResult.skip("sitemap_coverage", "no pages successfully crawled")
    else:
        normalized_sitemap = {_normalize_url(u) for u in graph.sitemap_urls}
        normalized_crawled = {_normalize_url(u) for u in crawled_ok}
        covered = len(normalized_crawled & normalized_sitemap)
        results["sitemap_coverage"] = CheckResult(
            check_id="sitemap_coverage",
            raw_value=covered / len(normalized_crawled),
            evidence={"crawled_pages": len(normalized_crawled), "covered_by_sitemap": covered},
        )

    error_pages = [
        {"url": url, "status_code": info.status_code, "error": info.error}
        for url, info in graph.pages.items()
        if info.status_code is None or info.status_code >= 400
    ]
    results["http_status_health"] = CheckResult(
        check_id="http_status_health",
        raw_value=len(error_pages),
        evidence={"error_pages": error_pages[:10], "total_checked": len(graph.pages)},
    )

    redirecting = [info for info in graph.pages.values() if info.redirect_hops > 0]
    if not redirecting:
        results["redirect_chain_length"] = CheckResult(
            check_id="redirect_chain_length", raw_value=1.0, evidence={"redirecting_pages": 0}
        )
    else:
        within_target = sum(1 for info in redirecting if info.redirect_hops <= 1)
        results["redirect_chain_length"] = CheckResult(
            check_id="redirect_chain_length",
            raw_value=within_target / len(redirecting),
            evidence={"redirecting_pages": len(redirecting), "max_hops_seen": max(i.redirect_hops for i in redirecting)},
        )

    if not graph.sitemap_urls:
        results["orphan_page_detection"] = CheckResult.skip(
            "orphan_page_detection", "no sitemap to cross-reference for orphan detection"
        )
    else:
        # "Reachable" means found via internal links anywhere during the crawl — either
        # actually visited (graph.pages) or discovered on a visited page but not
        # fetched because the page budget ran out (graph.discovered_uncrawled). Only
        # comparing against *visited* pages would flag most of a large sitemap as
        # "orphaned" purely because MULTI_PAGE_SAFETY_CAP didn't reach it yet — that's
        # a budget limit, not a real orphan. This is still a bounded-crawl
        # approximation (a page linked only from beyond DISCOVERY_TRACK_CAP's reach
        # would still show as a false orphan), same fundamental limitation any
        # crawl-budget-based orphan checker has.
        reachable = {_normalize_url(u) for u in graph.pages} | {_normalize_url(u) for u in graph.discovered_uncrawled}
        sample = list(graph.sitemap_urls)[:ORPHAN_SAMPLE_CAP]
        orphans = [u for u in sample if _normalize_url(u) not in reachable]
        results["orphan_page_detection"] = CheckResult(
            check_id="orphan_page_detection",
            raw_value=len(orphans),
            evidence={"orphaned_sample": orphans[:10], "sitemap_urls_checked": len(sample)},
            confidence=0.6,
        )

    if not crawled_ok:
        results["click_depth_to_key_pages"] = CheckResult.skip("click_depth_to_key_pages", "no pages successfully crawled")
    else:
        within_target = sum(1 for info in crawled_ok.values() if info.depth <= KEY_PAGE_CLICK_DEPTH_TARGET)
        results["click_depth_to_key_pages"] = CheckResult(
            check_id="click_depth_to_key_pages",
            raw_value=within_target / len(crawled_ok),
            evidence={"pages_within_target": within_target, "total_pages": len(crawled_ok), "target_depth": KEY_PAGE_CLICK_DEPTH_TARGET},
        )

    found_path = None
    for path in API_EXPORT_PATHS:
        if _fetch(urljoin(f"https://{graph.domain}/", path.lstrip("/"))).ok:
            found_path = path
            break
    results["structured_content_export"] = CheckResult(
        check_id="structured_content_export",
        raw_value=found_path is not None,
        evidence={"checked_paths": API_EXPORT_PATHS, "found_path": found_path},
    )

    all_dates = [d for info in graph.pages.values() for d in info.dates]
    parsed_dates = sorted({d for d in (_parse_date(v) for v in all_dates) if d})
    if len(parsed_dates) < 3:
        results["publishing_cadence"] = CheckResult.skip(
            "publishing_cadence", "not enough dated content found to assess cadence"
        )
    else:
        gaps = [(parsed_dates[i + 1] - parsed_dates[i]).days for i in range(len(parsed_dates) - 1)]
        good_gaps = sum(1 for g in gaps if g <= PUBLISHING_CADENCE_MAX_GAP_DAYS)
        results["publishing_cadence"] = CheckResult(
            check_id="publishing_cadence",
            raw_value=good_gaps / len(gaps),
            evidence={"dated_pages": len(parsed_dates), "max_gap_days": max(gaps), "gap_threshold_days": PUBLISHING_CADENCE_MAX_GAP_DAYS},
        )

    checked = [(url, info.status_code is not None and info.status_code < 400) for url, info in graph.pages.items()]
    half = LINK_CHECK_SAMPLE_CAP // 2
    extra_candidates = list(graph.discovered_uncrawled)[:half] + list(graph.external_links_sample)[:half]
    for url in extra_candidates:
        checked.append((url, _check_link_ok(url)))
    if not checked:
        results["broken_link_rate"] = CheckResult.skip("broken_link_rate", "no links available to check")
    else:
        broken = sum(1 for _, ok in checked if not ok)
        results["broken_link_rate"] = CheckResult(
            check_id="broken_link_rate",
            raw_value=1 - broken / len(checked),
            evidence={"links_checked": len(checked), "broken_count": broken},
        )

    return results
