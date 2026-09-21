"""Backs External/Community Signals' developer_community_presence check — GitHub's
REST API is free and keyless (60 req/hour unauthenticated, 5000/hour with a token),
unlike search_api/the other still-stubbed engines in stub.py.

Same false-positive-resistant matching strategy as knowledge_graph_client.py: a
GitHub org login that merely resembles the company name isn't enough evidence (lots
of unrelated orgs share short, common names) — a candidate is only accepted once its
public profile's declared website (the `blog` field) actually references
company_domain.
"""

import re
from datetime import datetime, timedelta, timezone

import requests

from open_aeo import evidence_log
from open_aeo.audit.engines.base import CheckResult
from open_aeo.config import GITHUB_TOKEN

TIMEOUT_SECONDS = 8
API_ROOT = "https://api.github.com"
USER_AGENT = "OpenAeoAuditBot/0.1 (AEO audit framework; github.com/knotking/open-aeo)"
RECENT_PUSH_WINDOW_DAYS = 365
CANDIDATE_LIMIT = 5
REPO_SAMPLE_SIZE = 30

CHECK_ID = "developer_community_presence"


def _headers() -> dict:
    headers = {"User-Agent": USER_AGENT, "Accept": "application/vnd.github+json"}
    if GITHUB_TOKEN:
        headers["Authorization"] = f"Bearer {GITHUB_TOKEN}"
    return headers


def _get(path: str, params: dict | None = None, purpose: str = "") -> dict | list | None:
    try:
        resp = requests.get(f"{API_ROOT}{path}", params=params, headers=_headers(), timeout=TIMEOUT_SECONDS)
        evidence_log.record(resp.url, purpose or f"GitHub API — {path}", f"HTTP {resp.status_code}")
        if resp.status_code != 200:
            return None
        return resp.json()
    except (requests.RequestException, ValueError) as exc:
        evidence_log.record(f"{API_ROOT}{path}", purpose or f"GitHub API — {path}", f"error: {exc}")
        return None


def _slug_candidates(company_name: str, company_domain: str) -> list[str]:
    root = company_domain.split(".")[0]
    name_slug = re.sub(r"[^a-z0-9]", "", company_name.lower())
    seen: list[str] = []
    for candidate in (root.lower(), name_slug):
        if candidate and candidate not in seen:
            seen.append(candidate)
    return seen


def _domain_matches(blog: str | None, company_domain: str) -> bool:
    return bool(blog) and company_domain.lower() in blog.lower()


def _find_org(company_name: str, company_domain: str) -> dict | None:
    # Direct-lookup path first: exact org logins are the common case (github.com/mongodb,
    # github.com/stripe) and cost one request instead of a search call.
    for slug in _slug_candidates(company_name, company_domain):
        org = _get(f"/orgs/{slug}")
        if org and isinstance(org, dict) and _domain_matches(org.get("blog"), company_domain):
            return org

    # Fall back to search, still gated on the same domain-verification requirement so a
    # same-named-but-unrelated org isn't mistaken for the real one.
    search = _get("/search/users", params={"q": f"{company_name} type:org", "per_page": CANDIDATE_LIMIT})
    if not search or not isinstance(search, dict):
        return None
    for item in search.get("items", [])[:CANDIDATE_LIMIT]:
        login = item.get("login")
        if not login:
            continue
        org = _get(f"/orgs/{login}")
        if org and isinstance(org, dict) and _domain_matches(org.get("blog"), company_domain):
            return org
    return None


def _repo_activity(org_login: str) -> tuple[int, datetime | None]:
    repos = _get(f"/orgs/{org_login}/repos", params={"sort": "pushed", "per_page": REPO_SAMPLE_SIZE, "type": "public"})
    if not repos or not isinstance(repos, list):
        return 0, None

    total_stars = sum(r.get("stargazers_count", 0) for r in repos)
    most_recent_push = None
    for repo in repos:
        pushed_at = repo.get("pushed_at")
        if not pushed_at:
            continue
        pushed = datetime.fromisoformat(pushed_at.replace("Z", "+00:00"))
        if most_recent_push is None or pushed > most_recent_push:
            most_recent_push = pushed
    return total_stars, most_recent_push


def run_checks(company_name: str, company_domain: str) -> dict[str, CheckResult]:
    org = _find_org(company_name, company_domain)
    if not org:
        return {CHECK_ID: CheckResult(check_id=CHECK_ID, raw_value=0.0, evidence={"matched": False}, confidence=0.7)}

    org_login = org.get("login", "")
    total_stars, most_recent_push = _repo_activity(org_login)

    recently_active = (
        most_recent_push is not None
        and (datetime.now(timezone.utc) - most_recent_push) <= timedelta(days=RECENT_PUSH_WINDOW_DAYS)
    )
    tracked = {
        "org_found": True,
        "has_stars": total_stars > 0,
        "recently_active": recently_active,
    }
    completeness = sum(1.0 for v in tracked.values() if v) / len(tracked)

    return {
        CHECK_ID: CheckResult(
            check_id=CHECK_ID,
            raw_value=completeness,
            evidence={
                "org_login": org_login,
                "public_repos": org.get("public_repos"),
                "total_stars_sampled": total_stars,
                "most_recent_push": most_recent_push.isoformat() if most_recent_push else None,
                "tracked": tracked,
            },
            confidence=0.9,
        )
    }
