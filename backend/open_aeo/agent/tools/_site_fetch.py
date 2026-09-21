"""Shared real-evidence site-fetch helper: robots.txt/sitemap.xml/llms.txt presence,
JSON-LD structured data types, and homepage content signals (title, meta/OG
description, a body text excerpt) for an arbitrary domain — direct HTTP checks, not
LLM speculation. Used by technical_scan.py (the audited company's own domain) and
competitor_research.py (a named competitor's domain), so both get the same
evidence-backed treatment instead of one being a copy of the other.
"""

import re

import requests
from bs4 import BeautifulSoup

from open_aeo import evidence_log

TIMEOUT_SECONDS = 8
TEXT_EXCERPT_MAX_CHARS = 1500


def _get(url: str, purpose: str = "site fetch") -> requests.Response | None:
    try:
        resp = requests.get(url, timeout=TIMEOUT_SECONDS, headers={"User-Agent": "OpenAeoAEOBot/0.1"})
        evidence_log.record(url, purpose, f"HTTP {resp.status_code}")
        return resp
    except requests.RequestException as exc:
        evidence_log.record(url, purpose, f"error: {exc}")
        return None


def _extract_content_signals(soup: BeautifulSoup) -> dict:
    title_tag = soup.find("title")
    page_title = title_tag.get_text(strip=True) if title_tag else ""

    meta_description = ""
    meta_tag = soup.find("meta", attrs={"name": "description"})
    if meta_tag and meta_tag.get("content"):
        meta_description = meta_tag["content"].strip()

    og_description = ""
    og_tag = soup.find("meta", attrs={"property": "og:description"})
    if og_tag and og_tag.get("content"):
        og_description = og_tag["content"].strip()

    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    text_excerpt = re.sub(r"\s+", " ", soup.get_text(separator=" ", strip=True))[:TEXT_EXCERPT_MAX_CHARS]

    return {
        "page_title": page_title,
        "meta_description": meta_description,
        "og_description": og_description,
        "text_excerpt": text_excerpt,
    }


def fetch_site_signals(domain: str) -> dict:
    """Real HTTP evidence for an arbitrary domain: robots.txt/sitemap.xml/llms.txt
    presence, JSON-LD structured data types, and homepage content signals. Doesn't
    include a Wikipedia lookup — that's an entity (company-name) lookup, not a site
    fetch, and only makes sense for the domain actually being audited, not every
    competitor scanned alongside it.
    """
    base = f"https://{domain}"

    robots_resp = _get(f"{base}/robots.txt", "checked robots.txt for crawl directives")
    has_robots = bool(robots_resp and robots_resp.status_code == 200)

    sitemap_resp = _get(f"{base}/sitemap.xml", "checked sitemap.xml presence")
    has_sitemap = bool(sitemap_resp and sitemap_resp.status_code == 200)

    llms_resp = _get(f"{base}/llms.txt", "checked llms.txt presence")
    has_llms_txt = bool(llms_resp and llms_resp.status_code == 200)

    home_resp = _get(base, "homepage fetch — structured data + content signals")
    structured_data_types: list[str] = []
    content_signals = {"page_title": "", "meta_description": "", "og_description": "", "text_excerpt": ""}
    if home_resp and home_resp.status_code == 200:
        soup = BeautifulSoup(home_resp.text, "html.parser")
        for script in soup.find_all("script", type="application/ld+json"):
            text = script.string or ""
            for match in re.finditer(r'"@type"\s*:\s*"([A-Za-z]+)"', text):
                structured_data_types.append(match.group(1))
        content_signals = _extract_content_signals(soup)

    return {
        "domain": domain,
        "has_robots_txt": has_robots,
        "has_sitemap_xml": has_sitemap,
        "has_llms_txt": has_llms_txt,
        "structured_data_types": sorted(set(structured_data_types)),
        "has_organization_schema": "Organization" in structured_data_types,
        "has_faq_schema": "FAQPage" in structured_data_types,
        **content_signals,
    }
