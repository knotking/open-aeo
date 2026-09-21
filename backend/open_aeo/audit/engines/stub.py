"""The not-implemented contract for engines that need infrastructure this build
doesn't have yet. STUBBED_ENGINES is empty as of this pass — every engine that used
to live here (js_renderer included, via a real Playwright integration — see
js_renderer.py) is real now. Kept as live infrastructure rather than deleted: it's
the forward-compat path a newly-added-but-not-yet-implemented engine would use again,
and executor.py's generic fallback loop still depends on it existing.

Checks dispatched here come back as skipped with a clear reason — never a fake score.
The scoring engine (open_aeo/audit/scoring/) must treat a skipped check as excluded
from its category's weighted average, not as a failing 0.

STUBBED_ENGINES lists exactly which engines this covers; each entry names what real
infrastructure would need to be added to implement it for real.
"""

from open_aeo.audit.engines.base import CheckResult

STUBBED_ENGINES: dict[str, str] = {}

# These 8 crawler-engine checks need a real multi-page crawl (a URL frontier,
# page-count budgeting, dedup, an internal link graph) beyond the opportunistic
# 3-extra-page fetch fetch_site_data does for single-page-lookup checks — now real,
# see crawl_site_graph/run_multipage_checks in crawler.py. Kept as a named set here
# so executor.py can tell whether a mode's plan needs the (potentially slower)
# multi-page crawl at all without importing crawler.py's internals.
MULTI_PAGE_CRAWL_CHECK_IDS = {
    "sitemap_coverage",
    "http_status_health",
    "redirect_chain_length",
    "orphan_page_detection",
    "publishing_cadence",
    "broken_link_rate",
    "click_depth_to_key_pages",
    "structured_content_export",
}

# llm_classifier.py's Full-tier checks (content_licensing_clarity,
# query_intent_coverage_breadth, content_depth_vs_complexity, original_data_examples,
# reddit_sentiment, stale_content_detection, verifiable_reviews_testimonials) are real
# now too — see run_full_tier_content_checks/run_reddit_sentiment_check in that module.


def run_checks(engine: str, check_ids: list[str]) -> dict[str, CheckResult]:
    reason = STUBBED_ENGINES.get(engine, f"engine {engine!r} not implemented")
    return {cid: CheckResult.skip(cid, reason) for cid in check_ids}
