"""Extracts JSON-LD structured data from a page and scores completeness against the
properties each schema.org type is expected to carry for AEO purposes.

Deterministic — no LLM involved. `structured_data_validity`'s raw_value is an error
count (a JSON-LD block that fails to parse), consistent with that check's
`penalty_curve` scoring_type in config.
"""

import datetime as dt
import json as jsonlib

from bs4 import BeautifulSoup

from open_aeo.audit.engines.base import CheckResult
from open_aeo.audit.engines.crawler import SiteData


def _extract_jsonld_blocks(html: str) -> tuple[list[dict], int]:
    """Returns (successfully-parsed JSON-LD objects, count of blocks that failed to
    parse)."""
    soup = BeautifulSoup(html, "html.parser")
    blocks: list[dict] = []
    error_count = 0
    for script in soup.find_all("script", type="application/ld+json"):
        raw = script.string
        if not raw:
            continue
        try:
            parsed = jsonlib.loads(raw)
        except (jsonlib.JSONDecodeError, TypeError):
            error_count += 1
            continue
        if isinstance(parsed, list):
            blocks.extend(b for b in parsed if isinstance(b, dict))
        elif isinstance(parsed, dict):
            # Some sites nest multiple entities under @graph
            if "@graph" in parsed and isinstance(parsed["@graph"], list):
                blocks.extend(b for b in parsed["@graph"] if isinstance(b, dict))
            else:
                blocks.append(parsed)
    return blocks, error_count


def _find_by_type(blocks: list[dict], *types: str) -> dict | None:
    wanted = {t.lower() for t in types}
    for b in blocks:
        block_type = b.get("@type")
        type_names = {block_type.lower()} if isinstance(block_type, str) else {
            t.lower() for t in (block_type or []) if isinstance(t, str)
        }
        if type_names & wanted:
            return b
    return None


def _completeness(obj: dict | None, required_props: list[str]) -> float:
    if obj is None:
        return 0.0
    present = sum(1 for p in required_props if obj.get(p))
    return present / len(required_props)


def run_checks(site: SiteData) -> dict[str, CheckResult]:
    html = site.homepage.text or ""
    blocks, ld_error_count = _extract_jsonld_blocks(html)

    org = _find_by_type(blocks, "Organization")
    article = _find_by_type(blocks, "Article", "BlogPosting", "NewsArticle")
    faq = _find_by_type(blocks, "FAQPage")
    product = _find_by_type(blocks, "Product", "SoftwareApplication")
    breadcrumb = _find_by_type(blocks, "BreadcrumbList")
    local_business = _find_by_type(blocks, "LocalBusiness")

    author = None
    publisher = None
    if article:
        author_val = article.get("author")
        author = author_val if isinstance(author_val, dict) else None
        publisher_val = article.get("publisher")
        publisher = publisher_val if isinstance(publisher_val, dict) else None

    results: dict[str, CheckResult] = {}

    results["organization_schema"] = CheckResult(
        check_id="organization_schema",
        raw_value=_completeness(org, ["name", "url", "logo", "sameAs"]),
        evidence=org,
    )

    results["article_schema"] = CheckResult(
        check_id="article_schema",
        raw_value=_completeness(article, ["headline", "author", "datePublished"]),
        evidence=article,
    )

    faq_entities = (faq or {}).get("mainEntity")
    has_faq_entities = isinstance(faq_entities, list) and len(faq_entities) > 0
    results["faqpage_schema"] = CheckResult(
        check_id="faqpage_schema",
        raw_value=1.0 if (faq is not None and has_faq_entities) else (0.5 if faq is not None else 0.0),
        evidence={"present": faq is not None, "entity_count": len(faq_entities) if isinstance(faq_entities, list) else 0},
    )

    results["product_schema"] = CheckResult(
        check_id="product_schema",
        raw_value=_completeness(product, ["name", "offers", "aggregateRating"]),
        evidence=product,
    )

    results["breadcrumblist_schema"] = CheckResult(
        check_id="breadcrumblist_schema",
        raw_value=bool(breadcrumb and breadcrumb.get("itemListElement")),
        evidence=breadcrumb,
    )

    results["author_schema"] = CheckResult(
        check_id="author_schema",
        raw_value=_completeness(author, ["name", "sameAs"]),
        evidence=author,
    )

    results["publisher_schema"] = CheckResult(
        check_id="publisher_schema",
        raw_value=_completeness(publisher, ["name", "logo"]),
        evidence=publisher,
    )

    date_published = (article or {}).get("datePublished") or (org or {}).get("datePublished")
    date_modified = (article or {}).get("dateModified") or (org or {}).get("dateModified")
    date_valid = False
    if date_published and date_modified:
        try:
            dp = dt.datetime.fromisoformat(date_published.replace("Z", "+00:00"))
            dm = dt.datetime.fromisoformat(date_modified.replace("Z", "+00:00"))
            now = dt.datetime.now(dt.timezone.utc)
            date_valid = dm >= dp and dp <= now and dm <= now
        except (ValueError, AttributeError):
            date_valid = False
    results["date_published_modified"] = CheckResult(
        check_id="date_published_modified",
        raw_value=date_valid,
        evidence={"datePublished": date_published, "dateModified": date_modified},
    )

    # Known limitation: without crawl history to diff against, "accuracy" is
    # approximated as "dateModified is valid AND genuinely differs from
    # datePublished" (i.e. shows at least one real update, not a copy-pasted
    # placeholder) rather than verified against an actual content diff.
    dates_differ = False
    if date_valid:
        try:
            dp = dt.datetime.fromisoformat(date_published.replace("Z", "+00:00"))
            dm = dt.datetime.fromisoformat(date_modified.replace("Z", "+00:00"))
            dates_differ = dm > dp
        except (ValueError, AttributeError):
            dates_differ = False
    results["date_modified_accuracy"] = CheckResult(
        check_id="date_modified_accuracy",
        raw_value=dates_differ,
        evidence={
            "datePublished": date_published,
            "dateModified": date_modified,
            "note": "approximated from date values only, no crawl-history diff available",
        },
    )

    same_as = (org or {}).get("sameAs") or []
    if isinstance(same_as, str):
        same_as = [same_as]
    results["sameas_completeness"] = CheckResult(
        check_id="sameas_completeness",
        raw_value=min(len(same_as) / 3, 1.0),
        evidence={"sameAs": same_as, "count": len(same_as)},
    )

    results["localbusiness_schema"] = CheckResult(
        check_id="localbusiness_schema",
        raw_value=_completeness(local_business, ["address", "geo", "openingHours"]),
        evidence=local_business,
    )

    offers = (product or {}).get("offers")
    results["machine_readable_pricing"] = CheckResult(
        check_id="machine_readable_pricing",
        raw_value=bool(offers),
        evidence=offers,
    )

    results["structured_data_validity"] = CheckResult(
        check_id="structured_data_validity",
        raw_value=ld_error_count,
        evidence={"total_blocks_found": len(blocks) + ld_error_count, "parse_errors": ld_error_count},
    )

    return results, same_as  # sameAs URLs handed back for crawler.sameas_cross_verification
