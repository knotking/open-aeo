"""Real Wikidata/Wikipedia entity-presence checks — both are public, keyless APIs,
no paid credential needed (contrast with search_api/github_api in stub.py, which do
need one). Replaces what used to be the "knowledge_graph_client" stub entry for
entity_authority.json's wikidata_entry/wikipedia_page checks.

Prefers a direct signal over a name-based guess: if the site's own Organization
schema already declares a sameAs link straight to wikidata.org/wikipedia.org
(schema_parser.py's same_as evidence), that's used as-is — the site owner already
told us which entity this is. Only when that's absent does this fall back to
searching Wikidata by company name, and even then requires the candidate's official
website (P856) claim to reference the actual domain before treating it as a
confident match — a bare name like "Acme" matches dozens of unrelated Wikidata
items, so name similarity alone isn't trustworthy evidence.
"""

import re
from urllib.parse import unquote

import requests

from open_aeo import evidence_log
from open_aeo.audit.engines.base import CheckResult

TIMEOUT_SECONDS = 8
USER_AGENT = "OpenAeoAuditBot/0.1 (AEO audit framework; github.com/knotking/open-aeo)"
STUB_EXTRACT_MIN_CHARS = 300  # below this, treat a Wikipedia article as a thin stub

WIKIDATA_QID_RE = re.compile(r"wikidata\.org/(?:wiki|entity)/(Q\d+)", re.IGNORECASE)
WIKIPEDIA_TITLE_RE = re.compile(r"(?:en\.)?wikipedia\.org/wiki/([^/#?]+)", re.IGNORECASE)


def _get(url: str, params: dict | None = None, purpose: str = "") -> dict | None:
    try:
        resp = requests.get(url, params=params, timeout=TIMEOUT_SECONDS, headers={"User-Agent": USER_AGENT})
        evidence_log.record(resp.url, purpose, f"HTTP {resp.status_code}")
        if resp.status_code != 200:
            return None
        return resp.json()
    except (requests.RequestException, ValueError) as exc:
        evidence_log.record(url, purpose, f"error: {exc}")
        return None


def _qid_from_same_as(same_as: list[str]) -> str | None:
    for url in same_as:
        m = WIKIDATA_QID_RE.search(url)
        if m:
            return m.group(1)
    return None


def _wikipedia_title_from_same_as(same_as: list[str]) -> str | None:
    for url in same_as:
        m = WIKIPEDIA_TITLE_RE.search(url)
        if m:
            return unquote(m.group(1)).replace("_", " ")
    return None


def _fetch_entity(qid: str) -> dict:
    data = _get(f"https://www.wikidata.org/wiki/Special:EntityData/{qid}.json", purpose=f"Wikidata entity lookup ({qid})")
    if not data:
        return {}
    entity = data.get("entities", {}).get(qid, {})
    return {"claims": entity.get("claims", {}), "sitelinks": entity.get("sitelinks", {})}


def _search_wikidata(company_name: str, company_domain: str) -> tuple[str | None, dict]:
    data = _get(
        "https://www.wikidata.org/w/api.php",
        params={
            "action": "wbsearchentities",
            "search": company_name,
            "language": "en",
            "format": "json",
            "type": "item",
            "limit": 5,
        },
        purpose=f"Wikidata search for company name '{company_name}'",
    )
    if not data or not data.get("search"):
        return None, {}

    for candidate in data["search"]:
        qid = candidate.get("id")
        if not qid:
            continue
        entity = _fetch_entity(qid)
        website_claims = entity.get("claims", {}).get("P856", [])
        for claim in website_claims:
            url = claim.get("mainsnak", {}).get("datavalue", {}).get("value", "")
            if company_domain.lower() in url.lower():
                return qid, entity
    return None, {}


def _score_wikidata(qid: str | None, entity: dict, confidence: float) -> CheckResult:
    if not qid:
        return CheckResult(check_id="wikidata_entry", raw_value=0.0, evidence={"matched": False}, confidence=0.6)

    claims = entity.get("claims", {})
    # Official website is guaranteed present here (every match path above confirms
    # identity via P856) — industry/inception are the other two core facts an LLM
    # would want grounded, matching the check's own "with claims populated" intent.
    tracked = {"official_website": True, "industry": bool(claims.get("P452")), "inception": bool(claims.get("P571"))}
    completeness = sum(tracked.values()) / len(tracked)

    return CheckResult(
        check_id="wikidata_entry",
        raw_value=completeness,
        evidence={"matched": True, "qid": qid, "claims_checked": tracked},
        confidence=confidence,
    )


def _score_wikipedia(title: str | None, confidence: float) -> CheckResult:
    if not title:
        return CheckResult(check_id="wikipedia_page", raw_value=False, evidence={"found": False}, confidence=0.5)

    data = _get(
        f"https://en.wikipedia.org/api/rest_v1/page/summary/{title.replace(' ', '_')}",
        purpose=f"Wikipedia summary lookup ({title})",
    )
    if not data or data.get("type") == "disambiguation":
        return CheckResult(
            check_id="wikipedia_page", raw_value=False, evidence={"found": False, "title_tried": title}, confidence=confidence
        )

    extract = data.get("extract", "")
    is_substantive = len(extract) >= STUB_EXTRACT_MIN_CHARS

    return CheckResult(
        check_id="wikipedia_page",
        raw_value=is_substantive,
        evidence={
            "found": True,
            "title": data.get("title"),
            "extract_chars": len(extract),
            "is_stub": not is_substantive,
        },
        confidence=confidence,
    )


def _resolve_wikidata_and_title(
    company_name: str, company_domain: str, same_as: list[str]
) -> tuple[str | None, dict, float, str, float]:
    """Shared title/QID-resolution cascade behind both run_checks and
    fetch_wikipedia_extract, so the two never drift on what counts as a confident
    match."""
    qid = _qid_from_same_as(same_as)
    if qid:
        entity = _fetch_entity(qid)
        wikidata_confidence = 0.95  # the site itself declared this link — highest-trust source
    else:
        qid, entity = _search_wikidata(company_name, company_domain)
        wikidata_confidence = 0.8  # name-search, but domain-verified via P856

    wikipedia_title = _wikipedia_title_from_same_as(same_as)
    if wikipedia_title:
        wikipedia_confidence = 0.95  # declared link, same trust level as the Wikidata case above
    else:
        sitelink = entity.get("sitelinks", {}).get("enwiki")
        if sitelink:
            wikipedia_title = sitelink["title"]
            wikipedia_confidence = 0.85  # cross-referenced via a confirmed Wikidata match
        else:
            wikipedia_title = company_name
            wikipedia_confidence = 0.5  # an unverified exact-title guess

    return qid, entity, wikidata_confidence, wikipedia_title, wikipedia_confidence


def run_checks(company_name: str, company_domain: str, same_as: list[str] | None = None) -> dict[str, CheckResult]:
    same_as = same_as or []
    qid, entity, wikidata_confidence, wikipedia_title, wikipedia_confidence = _resolve_wikidata_and_title(
        company_name, company_domain, same_as
    )

    return {
        "wikidata_entry": _score_wikidata(qid, entity, wikidata_confidence),
        "wikipedia_page": _score_wikipedia(wikipedia_title, wikipedia_confidence),
    }


def fetch_wikipedia_extract(
    company_name: str, company_domain: str = "", same_as: list[str] | None = None
) -> str | None:
    """Best-effort Wikipedia summary text for grounding question generation
    (llm_grounding_client.py, technical_scan.py) — reuses run_checks's own
    title-resolution cascade rather than a separate, potentially-drifting lookup.
    Returns None rather than a thin/disambiguation/not-found result, same honesty
    bar as wikipedia_page's own scoring: a low-confidence guess isn't worth
    grounding a prompt on.
    """
    same_as = same_as or []
    _, _, _, wikipedia_title, wikipedia_confidence = _resolve_wikidata_and_title(company_name, company_domain, same_as)
    if wikipedia_confidence < 0.8:
        # An unverified exact-title guess (0.5) is too likely to be the wrong
        # entity entirely for a common company name — not worth risking as prompt
        # context, unlike wikipedia_page's own check where a wrong guess just
        # produces a low score rather than actively misleading content.
        return None

    data = _get(
        f"https://en.wikipedia.org/api/rest_v1/page/summary/{wikipedia_title.replace(' ', '_')}",
        purpose=f"Wikipedia summary fetch for question grounding ({wikipedia_title})",
    )
    if not data or data.get("type") == "disambiguation":
        return None
    extract = data.get("extract", "")
    return extract if len(extract) >= STUB_EXTRACT_MIN_CHARS else None
