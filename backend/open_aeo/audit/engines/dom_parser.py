"""DOM-structure checks distinct from html_parser.py's simpler tag/text scans — kept
as its own module because the config declares a separate `dom_parser` engine, even
though today it's a single check operating on the same already-fetched homepage HTML.
"""

from bs4 import BeautifulSoup

from open_aeo.audit.engines.base import CheckResult
from open_aeo.audit.engines.crawler import SiteData

COMPARATIVE_KEYWORDS = ("vs", "versus", "compare", "comparison", "pricing", "plans", "tiers", "steps")


def run_checks(site: SiteData) -> dict[str, CheckResult]:
    if not site.homepage.text:
        return {"comparison_table_list_use": CheckResult.skip("comparison_table_list_use", "homepage fetch failed")}

    soup = BeautifulSoup(site.homepage.text, "html.parser")
    page_text = soup.get_text(separator=" ", strip=True).lower()
    looks_comparative = any(kw in page_text for kw in COMPARATIVE_KEYWORDS)

    has_table = bool(soup.find("table"))
    has_list = bool(soup.find(["ul", "ol"]))

    return {
        "comparison_table_list_use": CheckResult(
            check_id="comparison_table_list_use",
            raw_value=(has_table or has_list) if looks_comparative else True,
            evidence={
                "looks_comparative": looks_comparative,
                "has_table": has_table,
                "has_list": has_list,
            },
        )
    }
