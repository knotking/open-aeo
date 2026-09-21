"""Backs three checks across Content Quality, Entity Authority, and Internal Linking
that all need genuine named-entity recognition, not string matching: topical_coverage_
breadth, brand_name_consistency, and contextual_cross_linking. Uses spaCy's
en_core_web_sm — a small, local, keyless model, so unlike the paid-SERP-gated checks
in stub.py this needed no new credential, just a new dependency (see pyproject.toml /
Dockerfile).

topical_coverage_breadth is an honest approximation, flagged as such: there's no
per-industry taxonomy of "the category's core sub-topics" to compare against, so
breadth is measured as the number of distinct on-topic entities (orgs, products,
places, named concepts) mentioned across the crawled pages, floored against a fixed
expected count — a proxy for genuine topical range, not a literal taxonomy match.

brand_name_consistency and contextual_cross_linking are closer to literal
implementations of what their check definitions ask for: named-entity spelling
variants of the brand, and whether topically-overlapping pages (by shared entities)
actually link to each other.
"""

from difflib import SequenceMatcher
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

from open_aeo.audit.engines.base import CheckResult
from open_aeo.audit.engines.crawler import SiteData

CHECK_IDS = ["topical_coverage_breadth", "brand_name_consistency", "contextual_cross_linking"]

TOPIC_ENTITY_LABELS = {"ORG", "PRODUCT", "GPE", "EVENT", "WORK_OF_ART", "LAW", "NORP", "FAC"}
EXPECTED_TOPIC_COUNT = 15  # floor used to normalize distinct-entity count into a 0-1 breadth ratio
BRAND_MATCH_RATIO = 0.6  # SequenceMatcher threshold for "this ORG mention is a brand-name variant"
MAX_CHARS_PER_PAGE = 5000  # bounds spaCy processing time on very large pages

_NLP = None


def _get_nlp():
    global _NLP
    if _NLP is None:
        import spacy

        _NLP = spacy.load("en_core_web_sm")
    return _NLP


def _visible_text(html: str | None) -> str:
    if not html:
        return ""
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    return soup.get_text(separator=" ", strip=True)[:MAX_CHARS_PER_PAGE]


def _pages(site: SiteData) -> dict[str, tuple[str, str]]:
    """page_id -> (url, html), homepage plus whatever extra pages were fetched."""
    pages = {"homepage": (site.homepage.url, site.homepage.text)}
    for path, fr in site.extra_pages.items():
        if fr.text:
            pages[path] = (fr.url, fr.text)
    return {pid: (url, html) for pid, (url, html) in pages.items() if html}


def _entities_by_page(site: SiteData) -> dict[str, list] | None:
    try:
        nlp = _get_nlp()
    except Exception:  # noqa: BLE001 - model not installed/loadable
        return None

    result = {}
    for page_id, (_, html) in _pages(site).items():
        text = _visible_text(html)
        if not text.strip():
            continue
        doc = nlp(text)
        result[page_id] = list(doc.ents)
    return result


def _score_topical_coverage_breadth(entities_by_page: dict[str, list]) -> CheckResult:
    distinct_topics: set[str] = set()
    for ents in entities_by_page.values():
        for ent in ents:
            if ent.label_ in TOPIC_ENTITY_LABELS:
                distinct_topics.add(ent.text.strip().lower())

    if not distinct_topics:
        return CheckResult.skip("topical_coverage_breadth", "no topical entities detected in crawled content")

    ratio = min(1.0, len(distinct_topics) / EXPECTED_TOPIC_COUNT)
    return CheckResult(
        check_id="topical_coverage_breadth",
        raw_value=ratio,
        evidence={"distinct_topic_entities": len(distinct_topics), "expected_floor": EXPECTED_TOPIC_COUNT},
        confidence=0.55,  # entity-diversity is a coarse proxy for genuine taxonomy coverage
    )


def _score_brand_name_consistency(entities_by_page: dict[str, list], company_name: str) -> CheckResult:
    variants: dict[str, int] = {}
    for ents in entities_by_page.values():
        for ent in ents:
            if ent.label_ != "ORG":
                continue
            if SequenceMatcher(None, ent.text.lower(), company_name.lower()).ratio() >= BRAND_MATCH_RATIO:
                variants[ent.text.strip()] = variants.get(ent.text.strip(), 0) + 1

    total = sum(variants.values())
    if total == 0:
        return CheckResult.skip("brand_name_consistency", "brand name not found as a named entity in crawled content")

    dominant_count = max(variants.values())
    consistency = dominant_count / total
    return CheckResult(
        check_id="brand_name_consistency",
        raw_value=consistency,
        evidence={"variants": variants, "dominant_form": max(variants, key=variants.get)},
        confidence=0.75,
    )


def _linked_page_ids(html: str, base_url: str, pages: dict[str, tuple[str, str]]) -> set[str]:
    soup = BeautifulSoup(html, "html.parser")
    linked_paths = set()
    for a in soup.find_all("a", href=True):
        resolved = urljoin(base_url, a["href"])
        linked_paths.add(urlparse(resolved).path.rstrip("/") or "/")

    linked_ids = set()
    for page_id, (url, _) in pages.items():
        target_path = urlparse(url).path.rstrip("/") or "/"
        if target_path in linked_paths:
            linked_ids.add(page_id)
    return linked_ids


def _score_contextual_cross_linking(site: SiteData, entities_by_page: dict[str, list]) -> CheckResult:
    pages = _pages(site)
    page_ids = list(entities_by_page.keys())
    if len(page_ids) < 2:
        return CheckResult.skip("contextual_cross_linking", "fewer than 2 pages fetched — nothing to cross-link")

    topics_by_page = {
        pid: {e.text.strip().lower() for e in ents if e.label_ in TOPIC_ENTITY_LABELS}
        for pid, ents in entities_by_page.items()
    }

    related_pairs = 0
    linked_pairs = 0
    for i in range(len(page_ids)):
        for j in range(i + 1, len(page_ids)):
            a, b = page_ids[i], page_ids[j]
            if not (topics_by_page[a] & topics_by_page[b]):
                continue
            related_pairs += 1
            url_a, html_a = pages[a]
            url_b, html_b = pages[b]
            a_links_to_b = b in _linked_page_ids(html_a, url_a, pages)
            b_links_to_a = a in _linked_page_ids(html_b, url_b, pages)
            if a_links_to_b or b_links_to_a:
                linked_pairs += 1

    if related_pairs == 0:
        return CheckResult.skip("contextual_cross_linking", "no topically-related page pairs found among crawled pages")

    return CheckResult(
        check_id="contextual_cross_linking",
        raw_value=linked_pairs / related_pairs,
        evidence={"related_pairs": related_pairs, "linked_pairs": linked_pairs},
        confidence=0.6,
    )


def run_checks(site: SiteData, company_name: str) -> dict[str, CheckResult]:
    entities_by_page = _entities_by_page(site)
    if entities_by_page is None:
        return {cid: CheckResult.skip(cid, "spaCy model not available") for cid in CHECK_IDS}
    if not entities_by_page:
        return {cid: CheckResult.skip(cid, "no page content available to analyze") for cid in CHECK_IDS}

    return {
        "topical_coverage_breadth": _score_topical_coverage_breadth(entities_by_page),
        "brand_name_consistency": _score_brand_name_consistency(entities_by_page, company_name),
        "contextual_cross_linking": _score_contextual_cross_linking(site, entities_by_page),
    }
