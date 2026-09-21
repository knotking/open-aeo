"""Backs the organic Reddit mention checks (organic_community_mention_rate in Evidence
& Citations, reddit_organic_mention_rate in External/Community Signals) — the same
underlying measurement feeding two categories from different angles.

Reuses the plain OAuth/search helpers already built and tested in
open_aeo/agent/tools/reddit_search.py (_get_access_token, _search_one) rather than
duplicating them. Mention detection here is a simple substring match — genuine,
LLM-judged context/sentiment/competing-alternatives extraction is what the existing
ADK `reddit_mention_agent` pipeline does; duplicating that reasoning here would be
redundant rather than complementary, so this engine intentionally stays at the
"did a real discussion mention the brand" level.
"""

from open_aeo.agent.tools.reddit_search import _get_access_token, _search_one
from open_aeo.audit.engines.base import CheckResult
from open_aeo.config import GOOGLE_API_KEY

MODEL = "gemini-flash-latest"
DEFAULT_QUERY_COUNT = 4
CHECK_IDS = ["organic_community_mention_rate", "reddit_organic_mention_rate"]


def _generate_domain_free_queries(
    company_name: str, company_domain: str, competitors: list[str], count: int = DEFAULT_QUERY_COUNT
) -> list[str]:
    if not GOOGLE_API_KEY:
        return []
    from google import genai

    prompt = (
        f"A company operates in a product space; its domain is {company_domain}. "
        f"Without naming '{company_name}', '{company_domain}', or any of its "
        f"competitors ({', '.join(competitors) or 'none named'}), generate {count} "
        "natural-language Reddit search queries a real user would type when "
        "discussing this problem space or product category. One query per line, no "
        "numbering."
    )
    try:
        client = genai.Client(api_key=GOOGLE_API_KEY)
        response = client.models.generate_content(model=MODEL, contents=prompt)
        lines = [line.strip("-•* ").strip() for line in (response.text or "").splitlines() if line.strip()]
        return lines[:count]
    except Exception:  # noqa: BLE001
        return []


def run_checks(company_name: str, company_domain: str, competitors: list[str]) -> dict[str, CheckResult]:
    queries = _generate_domain_free_queries(company_name, company_domain, competitors)
    if not queries:
        return {cid: CheckResult.skip(cid, "domain-free query generation failed") for cid in CHECK_IDS}

    try:
        token = _get_access_token()
    except Exception:  # noqa: BLE001
        token = None

    all_results = []
    for query in queries:
        try:
            all_results.extend(_search_one(query, token))
        except Exception:  # noqa: BLE001
            continue

    if not all_results:
        return {cid: CheckResult.skip(cid, "no Reddit results retrieved") for cid in CHECK_IDS}

    name_lower = company_name.lower()
    mentions = [
        r for r in all_results if name_lower in (r.get("title", "") + " " + r.get("selftext", "")).lower()
    ]
    rate = len(mentions) / len(all_results)
    evidence = {"queries": queries, "total_results": len(all_results), "mentions": mentions}

    return {
        "organic_community_mention_rate": CheckResult(
            check_id="organic_community_mention_rate", raw_value=rate, evidence=evidence
        ),
        "reddit_organic_mention_rate": CheckResult(
            check_id="reddit_organic_mention_rate", raw_value=rate, evidence=evidence
        ),
    }
