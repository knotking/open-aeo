"""Backs the last 7 checks that needed a paid-SERP-style credential: knowledge_panel_
presence and third_party_directory_presence/backlink_authority_proxy (Entity
Authority), third_party_citation_diversity (Evidence & Citations), and
forum_devcommunity_mentions/review_platform_ratings/press_media_mentions (External/
Community Signals).

Two Google APIs, both free-tier, both needing GOOGLE_CSE_API_KEY:
  - Custom Search JSON API (also needs GOOGLE_CSE_CX, a Programmable Search Engine ID
    configured to search the entire web) — used for the 6 checks that are genuinely
    "does content about this brand appear on this type of site."
  - Knowledge Graph Search API (needs only the API key) — the actual data source a
    Google Knowledge Panel draws from, so knowledge_panel_presence queries it
    directly rather than trying to scrape a live Google SERP for a UI feature (which
    would need a headless browser — the one gap this project still doesn't have).

third_party_citation_diversity is deliberately *not* a separate API call: it's
computed by reusing the domain/directory/forum/press searches already run for the
other checks, since "how many distinct source types cite this domain" is exactly
what those four searches already answer together — one fewer call against a
100-query/day free quota.

The site lists below (DIRECTORY_DOMAINS, REVIEW_DOMAINS, FORUM_DOMAINS,
PRESS_DOMAINS) are small, curated, and not exhaustive — an honest proxy for "a
well-known site of this type," not a claim of covering every relevant platform.
"""

import re
from urllib.parse import urlparse

import requests

from open_aeo import evidence_log
from open_aeo.audit.engines.base import CheckResult
from open_aeo.config import GOOGLE_CSE_API_KEY, GOOGLE_CSE_CX

TIMEOUT_SECONDS = 10
CSE_URL = "https://www.googleapis.com/customsearch/v1"
KG_URL = "https://kgsearch.googleapis.com/v1/entities:search"
RESULTS_PER_QUERY = 10

DIRECTORY_DOMAINS = ["g2.com", "capterra.com", "crunchbase.com", "producthunt.com", "getapp.com", "trustradius.com", "softwareadvice.com"]
REVIEW_DOMAINS = ["g2.com", "capterra.com", "trustpilot.com", "trustradius.com", "getapp.com"]
FORUM_DOMAINS = ["stackoverflow.com", "news.ycombinator.com", "dev.to", "reddit.com", "discourse.org", "quora.com"]
PRESS_DOMAINS = ["techcrunch.com", "theverge.com", "wired.com", "forbes.com", "businessinsider.com", "reuters.com", "bloomberg.com", "venturebeat.com", "arstechnica.com", "engadget.com", "cnbc.com", "wsj.com"]

DIRECTORY_TARGET = 2  # "Present on ≥2 relevant directories"
CITATION_TYPE_TARGET = 3  # "≥3 distinct source types"
BACKLINK_DOMAIN_FLOOR = 10  # arbitrary "good" floor for a coarse referring-domain-diversity proxy
RATING_RE = re.compile(r"(\d(?:\.\d)?)\s*(?:/\s*5|out of 5|stars?|★)", re.IGNORECASE)

CHECK_IDS = [
    "knowledge_panel_presence",
    "third_party_directory_presence",
    "backlink_authority_proxy",
    "third_party_citation_diversity",
    "forum_devcommunity_mentions",
    "review_platform_ratings",
    "press_media_mentions",
]


def _registrable_domain(url: str) -> str:
    netloc = urlparse(url).netloc.lower()
    return netloc[4:] if netloc.startswith("www.") else netloc


def _cse_search(
    query: str, date_restrict: str | None = None, num: int = RESULTS_PER_QUERY, purpose: str = ""
) -> list[dict] | None:
    params = {"key": GOOGLE_CSE_API_KEY, "cx": GOOGLE_CSE_CX, "q": query, "num": num}
    if date_restrict:
        params["dateRestrict"] = date_restrict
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


def _kg_search(query: str) -> list[dict] | None:
    params = {"key": GOOGLE_CSE_API_KEY, "query": query, "limit": 5, "indent": "False"}
    label = f"Google Knowledge Graph Search: {query}"
    try:
        resp = requests.get(KG_URL, params=params, timeout=TIMEOUT_SECONDS)
        evidence_log.record(resp.url, label, f"HTTP {resp.status_code}")
        if resp.status_code != 200:
            return None
        return resp.json().get("itemListElement", [])
    except (requests.RequestException, ValueError) as exc:
        evidence_log.record(KG_URL, label, f"error: {exc}")
        return None


def _matched_domains(items: list[dict], allowed: list[str]) -> set[str]:
    allowed_set = set(allowed)
    return {d for d in (_registrable_domain(item.get("link", "")) for item in items) if d in allowed_set}


def _score_knowledge_panel(company_name: str, company_domain: str) -> CheckResult:
    elements = _kg_search(company_name)
    if elements is None:
        return CheckResult.skip("knowledge_panel_presence", "Knowledge Graph Search API request failed")

    for element in elements:
        result = element.get("result", {})
        name = result.get("name", "")
        url = result.get("url", "")
        types = result.get("@type", [])
        domain_verified = bool(url) and company_domain.lower() in url.lower()
        is_org_like = any(t in ("Organization", "Corporation", "LocalBusiness") for t in types)
        if domain_verified or (is_org_like and name.lower() == company_name.lower()):
            return CheckResult(
                check_id="knowledge_panel_presence",
                raw_value=True,
                evidence={"matched_name": name, "types": types, "domain_verified": domain_verified, "score": element.get("resultScore")},
                confidence=0.9 if domain_verified else 0.7,
            )

    return CheckResult(check_id="knowledge_panel_presence", raw_value=False, evidence={"matched": False}, confidence=0.7)


def _score_directory_presence(matched: set[str]) -> CheckResult:
    ratio = min(1.0, len(matched) / DIRECTORY_TARGET)
    return CheckResult(
        check_id="third_party_directory_presence",
        raw_value=ratio,
        evidence={"matched_directories": sorted(matched), "target": DIRECTORY_TARGET},
        confidence=0.8,
    )


def _score_forum_mentions(matched: set[str]) -> CheckResult:
    return CheckResult(
        check_id="forum_devcommunity_mentions",
        raw_value=bool(matched),
        evidence={"matched_forums": sorted(matched)},
        confidence=0.75,
    )


def _score_press_mentions(matched: set[str]) -> CheckResult:
    return CheckResult(
        check_id="press_media_mentions",
        raw_value=bool(matched),
        evidence={"matched_outlets": sorted(matched), "window": "past 12 months"},
        confidence=0.75,
    )


def _score_review_ratings(items: list[dict]) -> CheckResult:
    matched = [item for item in items if _registrable_domain(item.get("link", "")) in REVIEW_DOMAINS]
    if not matched:
        return CheckResult(check_id="review_platform_ratings", raw_value=0.0, evidence={"listed": False}, confidence=0.8)

    rating = None
    for item in matched:
        m = RATING_RE.search(item.get("snippet", ""))
        if m:
            rating = float(m.group(1))
            break

    tracked = {"listed": True, "has_extractable_rating": rating is not None, "rating_above_4": bool(rating and rating >= 4.0)}
    completeness = sum(1.0 for v in tracked.values() if v) / len(tracked)
    return CheckResult(
        check_id="review_platform_ratings",
        raw_value=completeness,
        evidence={"platforms": sorted({_registrable_domain(i.get("link", "")) for i in matched}), "rating_found": rating, "tracked": tracked},
        confidence=0.8,
    )


def _score_backlink_proxy(company_domain: str, items: list[dict] | None) -> CheckResult:
    if items is None:
        return CheckResult.skip("backlink_authority_proxy", "Custom Search API request failed")
    referring_domains = {_registrable_domain(item.get("link", "")) for item in items} - {company_domain.lower()}
    ratio = min(1.0, len(referring_domains) / BACKLINK_DOMAIN_FLOOR)
    return CheckResult(
        check_id="backlink_authority_proxy",
        raw_value=ratio,
        evidence={
            "referring_domains_sampled": sorted(referring_domains),
            "note": "coarse proxy from top search results mentioning the domain, not a real backlink index",
        },
        confidence=0.5,
    )


def _score_citation_diversity(type_matches: dict[str, set[str]]) -> CheckResult:
    types_found = [t for t, matched in type_matches.items() if matched]
    ratio = min(1.0, len(types_found) / CITATION_TYPE_TARGET)
    return CheckResult(
        check_id="third_party_citation_diversity",
        raw_value=ratio,
        evidence={"source_types_found": types_found, "target": CITATION_TYPE_TARGET},
        confidence=0.75,
    )


def run_checks(company_name: str, company_domain: str) -> dict[str, CheckResult]:
    results: dict[str, CheckResult] = {}

    if GOOGLE_CSE_API_KEY:
        results["knowledge_panel_presence"] = _score_knowledge_panel(company_name, company_domain)
    else:
        results["knowledge_panel_presence"] = CheckResult.skip("knowledge_panel_presence", "no GOOGLE_CSE_API_KEY configured")

    if not (GOOGLE_CSE_API_KEY and GOOGLE_CSE_CX):
        cse_dependent = [cid for cid in CHECK_IDS if cid != "knowledge_panel_presence"]
        for cid in cse_dependent:
            results[cid] = CheckResult.skip(cid, "no GOOGLE_CSE_API_KEY/GOOGLE_CSE_CX configured")
        return results

    directory_query = f'"{company_name}" (' + " OR ".join(f"site:{d}" for d in DIRECTORY_DOMAINS) + ")"
    forum_query = f'"{company_name}" (' + " OR ".join(f"site:{d}" for d in FORUM_DOMAINS) + ")"
    review_query = f'"{company_name}" (' + " OR ".join(f"site:{d}" for d in REVIEW_DOMAINS) + ")"
    press_query = f'"{company_name}" (' + " OR ".join(f"site:{d}" for d in PRESS_DOMAINS) + ")"
    backlink_query = f'"{company_domain}" -site:{company_domain}'

    directory_items = _cse_search(directory_query, purpose="Custom Search — third-party directory presence")
    forum_items = _cse_search(forum_query, purpose="Custom Search — forum/dev-community mentions")
    review_items = _cse_search(review_query, purpose="Custom Search — review platform ratings")
    press_items = _cse_search(press_query, date_restrict="y1", purpose="Custom Search — press/media mentions (past 12mo)")
    backlink_items = _cse_search(backlink_query, purpose="Custom Search — backlink authority proxy")

    directory_matched = _matched_domains(directory_items or [], DIRECTORY_DOMAINS)
    forum_matched = _matched_domains(forum_items or [], FORUM_DOMAINS)
    review_matched = _matched_domains(review_items or [], REVIEW_DOMAINS)
    press_matched = _matched_domains(press_items or [], PRESS_DOMAINS)

    results["third_party_directory_presence"] = (
        _score_directory_presence(directory_matched)
        if directory_items is not None
        else CheckResult.skip("third_party_directory_presence", "Custom Search API request failed")
    )
    results["forum_devcommunity_mentions"] = (
        _score_forum_mentions(forum_matched)
        if forum_items is not None
        else CheckResult.skip("forum_devcommunity_mentions", "Custom Search API request failed")
    )
    results["review_platform_ratings"] = (
        _score_review_ratings(review_items) if review_items is not None else CheckResult.skip("review_platform_ratings", "Custom Search API request failed")
    )
    results["press_media_mentions"] = (
        _score_press_mentions(press_matched)
        if press_items is not None
        else CheckResult.skip("press_media_mentions", "Custom Search API request failed")
    )
    results["backlink_authority_proxy"] = _score_backlink_proxy(company_domain, backlink_items)
    results["third_party_citation_diversity"] = _score_citation_diversity(
        {"directory": directory_matched, "review": review_matched, "forum": forum_matched, "press": press_matched}
    )

    return results
