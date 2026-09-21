"""Executes the generated Reddit queries and collects raw discussion snippets for the
mention-analysis stage.

Uses Reddit's OAuth API (client_credentials grant — read-only, no Reddit user login
needed) when REDDIT_CLIENT_ID/REDDIT_CLIENT_SECRET are configured. This is the
supported path: Reddit tightened access in 2023, and its public search.json endpoint
now blocks unauthenticated/datacenter traffic more often than not (confirmed directly
against this deployment). If no credentials are configured, this falls back to that
public endpoint anyway — each query fails independently rather than raising, so a
missing/blocked Reddit integration degrades to zero results instead of failing the run.
"""

import time

import requests
from google.adk.tools.tool_context import ToolContext

from open_aeo import evidence_log
from open_aeo.config import REDDIT_CLIENT_ID, REDDIT_CLIENT_SECRET, REDDIT_USER_AGENT

TOKEN_URL = "https://www.reddit.com/api/v1/access_token"
PUBLIC_SEARCH_URL = "https://www.reddit.com/search.json"
OAUTH_SEARCH_URL = "https://oauth.reddit.com/search"
RESULTS_PER_QUERY = 5
SELFTEXT_MAX_CHARS = 800
TIMEOUT_SECONDS = 10
DELAY_BETWEEN_REQUESTS_SECONDS = 1.0
TOKEN_EXPIRY_SAFETY_MARGIN_SECONDS = 60

# Cached across calls within a process so a multi-query run (and later runs in the
# same server process) don't re-authenticate for every request.
_token_cache: dict[str, str | float | None] = {"access_token": None, "expires_at": 0.0}


def _get_access_token() -> str | None:
    """Returns a cached or freshly-fetched OAuth token, or None if no app credentials
    are configured (caller falls back to the public endpoint in that case)."""
    if not REDDIT_CLIENT_ID or not REDDIT_CLIENT_SECRET:
        return None

    if _token_cache["access_token"] and time.time() < _token_cache["expires_at"]:
        return _token_cache["access_token"]  # type: ignore[return-value]

    resp = requests.post(
        TOKEN_URL,
        auth=(REDDIT_CLIENT_ID, REDDIT_CLIENT_SECRET),
        data={"grant_type": "client_credentials"},
        headers={"User-Agent": REDDIT_USER_AGENT},
        timeout=TIMEOUT_SECONDS,
    )
    resp.raise_for_status()
    data = resp.json()
    _token_cache["access_token"] = data["access_token"]
    _token_cache["expires_at"] = time.time() + data.get("expires_in", 3600) - TOKEN_EXPIRY_SAFETY_MARGIN_SECONDS
    return _token_cache["access_token"]  # type: ignore[return-value]


def _parse_results(payload: dict) -> list[dict]:
    results = []
    for child in payload.get("data", {}).get("children", []):
        post = child.get("data", {})
        results.append(
            {
                "subreddit": post.get("subreddit_name_prefixed") or f"r/{post.get('subreddit', '')}",
                "title": post.get("title", ""),
                "selftext": (post.get("selftext") or "")[:SELFTEXT_MAX_CHARS],
                "permalink": f"https://www.reddit.com{post.get('permalink', '')}",
                "score": post.get("score", 0),
                "num_comments": post.get("num_comments", 0),
            }
        )
    return results


def _search_one(query: str, access_token: str | None) -> list[dict]:
    if access_token:
        url = OAUTH_SEARCH_URL
        headers = {"User-Agent": REDDIT_USER_AGENT, "Authorization": f"Bearer {access_token}"}
    else:
        url = PUBLIC_SEARCH_URL
        headers = {"User-Agent": REDDIT_USER_AGENT}

    resp = requests.get(
        url,
        params={"q": query, "sort": "relevance", "limit": RESULTS_PER_QUERY},
        headers=headers,
        timeout=TIMEOUT_SECONDS,
    )
    resp.raise_for_status()
    results = _parse_results(resp.json())
    evidence_log.record(resp.url, f"Reddit search: {query}", f"{len(results)} results")
    return results


def search_reddit(tool_context: ToolContext) -> dict:
    """Runs every query from the Reddit query plan and collects raw discussion
    snippets, grouped by the query that surfaced them. A query that errors records an
    'error' entry instead of raising, so one bad query (or a missing/blocked Reddit
    integration entirely) doesn't lose the rest or fail the run."""
    queries = tool_context.state["reddit_query_plan"]["queries"]

    try:
        access_token = _get_access_token()
    except requests.RequestException:
        access_token = None  # OAuth token fetch failed — fall back to public endpoint

    results_by_query: dict[str, list[dict]] = {}
    for i, query in enumerate(queries):
        try:
            results_by_query[query] = _search_one(query, access_token)
        except requests.RequestException as exc:
            results_by_query[query] = [{"error": str(exc)}]
        if i < len(queries) - 1:
            time.sleep(DELAY_BETWEEN_REQUESTS_SECONDS)

    tool_context.state["reddit_results"] = results_by_query
    return results_by_query
