"""A standalone, one-off "what is this site" fetch for property registration —
distinct from `open_aeo.agent.tools.technical_scan.scan_site`, which extracts the
same class of signal (title/meta description/OG description) but only as an ADK
tool bound to a pipeline's `ToolContext`. This is a plain function, callable from
a plain API request, doing one HTTP GET with the same timeout budget.

Best-effort by design: a domain that isn't live yet, times out, or 404s is still a
valid thing to register — callers get all-empty fields back, never an exception.
"""

from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

TIMEOUT_SECONDS = 8
USER_AGENT = "OpenAeoBot/0.1 (site metadata fetch)"

_EMPTY = {"site_title": None, "site_description": None, "favicon_url": None}


def _find_favicon(soup: BeautifulSoup, base_url: str) -> str:
    for link in soup.find_all("link"):
        rel = link.get("rel")
        rel_values = {r.lower() for r in rel} if isinstance(rel, list) else {str(rel).lower()}
        if ("icon" in rel_values or "shortcut icon" in rel_values) and link.get("href"):
            return urljoin(base_url, link["href"])
    # Unverified conventional fallback — no second request just to check it exists.
    return urljoin(base_url, "/favicon.ico")


def fetch_site_metadata(domain: str) -> dict:
    base_url = f"https://{domain}"
    try:
        resp = requests.get(base_url, timeout=TIMEOUT_SECONDS, headers={"User-Agent": USER_AGENT})
    except requests.RequestException:
        return dict(_EMPTY)

    if resp.status_code >= 400 or not resp.text:
        return dict(_EMPTY)

    soup = BeautifulSoup(resp.text, "html.parser")

    title_tag = soup.find("title")
    site_title = title_tag.get_text(strip=True) if title_tag else None

    site_description = None
    meta_tag = soup.find("meta", attrs={"name": "description"})
    if meta_tag and meta_tag.get("content"):
        site_description = meta_tag["content"].strip()
    if not site_description:
        og_tag = soup.find("meta", attrs={"property": "og:description"})
        if og_tag and og_tag.get("content"):
            site_description = og_tag["content"].strip()

    return {
        "site_title": site_title or None,
        "site_description": site_description or None,
        "favicon_url": _find_favicon(soup, base_url),
    }
