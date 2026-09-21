"""Real-evidence competitive research: resolves a named competitor to its own
domain (best-effort, via Google Custom Search — explicit skip, not a guess, when no
confident match is found or no credential is configured), fetches that domain's own
homepage content signals the same way technical_scan.py does for the audited
company (_site_fetch.fetch_site_signals), and searches for head-to-head comparison
content ("X vs Y") to see whether the two already show up together in existing
discussion. Deliberately not LLM speculation — same "real HTTP evidence, honest
skip on missing credentials" posture as technical_scan.py and
audit/engines/search_api.py.
"""

from urllib.parse import urlparse

import requests
from google.adk.tools.tool_context import ToolContext

from open_aeo import evidence_log
from open_aeo.agent.tools._site_fetch import fetch_site_signals
from open_aeo.config import GOOGLE_CSE_API_KEY, GOOGLE_CSE_CX

TIMEOUT_SECONDS = 10
CSE_URL = "https://www.googleapis.com/customsearch/v1"


def _registrable_domain(url: str) -> str:
    netloc = urlparse(url).netloc.lower()
    return netloc[4:] if netloc.startswith("www.") else netloc


def _cse_search(query: str, num: int = 5, purpose: str = "") -> list[dict] | None:
    params = {"key": GOOGLE_CSE_API_KEY, "cx": GOOGLE_CSE_CX, "q": query, "num": num}
    label = purpose or f"Google Custom Search: {query}"
    try:
        resp = requests.get(CSE_URL, params=params, timeout=TIMEOUT_SECONDS)
        evidence_log.record(resp.url, label, f"HTTP {resp.status_code}")
        if resp.status_code != 200:
            return None
        return resp.json().get("items", [])
    except (requests.RequestException, ValueError) as exc:
        evidence_log.record(CSE_URL, label, f"error: {exc}")
        return None


def _resolve_competitor_domain(competitor_name: str) -> str | None:
    items = _cse_search(
        f'"{competitor_name}" official site',
        num=3,
        purpose=f"resolve domain for competitor '{competitor_name}'",
    )
    if not items:
        return None
    domain = _registrable_domain(items[0].get("link", ""))
    return domain or None


def research_competitor(competitor_name: str, tool_context: ToolContext) -> dict:
    """Gathers real, evidence-backed findings about one named competitor: their own
    homepage's self-positioning (if a confident domain match is found) and whether
    comparison content between them and the audited company already exists.

    Call this once per competitor, then decide which write_competitive_signal calls
    the evidence actually supports — never write a signal for a piece that came back
    None/empty here.

    Args:
      competitor_name: the competitor's name, as supplied at research-run trigger
        time.

    Returns a dict with `skipped`/`skip_reason` when no CSE credentials are
    configured, otherwise `resolved_domain`, `self_positioning` (domain/page_title/
    meta_description/og_description, or None if no confident domain match), and
    `comparison_urls` (URLs where the audited company and this competitor already
    appear together in search results, possibly empty).
    """
    company_name = tool_context.state["company_name"]

    if not (GOOGLE_CSE_API_KEY and GOOGLE_CSE_CX):
        return {
            "competitor_name": competitor_name,
            "skipped": True,
            "skip_reason": "no GOOGLE_CSE_API_KEY/GOOGLE_CSE_CX configured",
        }

    resolved_domain = _resolve_competitor_domain(competitor_name)
    self_positioning = None
    if resolved_domain:
        site_signals = fetch_site_signals(resolved_domain)
        if site_signals.get("page_title") or site_signals.get("meta_description"):
            self_positioning = {
                "domain": resolved_domain,
                "page_title": site_signals["page_title"],
                "meta_description": site_signals["meta_description"],
                "og_description": site_signals["og_description"],
            }

    comparison_items = _cse_search(
        f'"{company_name}" vs "{competitor_name}"',
        num=5,
        purpose=f"comparison content search: {company_name} vs {competitor_name}",
    )
    comparison_urls = [item["link"] for item in (comparison_items or []) if item.get("link")]

    return {
        "competitor_name": competitor_name,
        "skipped": False,
        "resolved_domain": resolved_domain,
        "self_positioning": self_positioning,
        "comparison_urls": comparison_urls,
    }
