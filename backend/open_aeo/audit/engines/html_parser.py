"""Heuristic HTML-structure checks — no LLM, no JS execution. Operates on whatever
pages crawler.py fetched (homepage always; /about, /contact, /privacy opportunistically
at "fast" mode scope). A page that wasn't fetched (e.g. Quick mode's homepage-only
scope) simply can't contribute evidence to a check that needed it — that check scores
as not-found rather than raising, which is an honest reflection of what a homepage-only
audit can actually see.
"""

import re

from bs4 import BeautifulSoup

from open_aeo.audit.engines.base import CheckResult
from open_aeo.audit.engines.crawler import SiteData

QUESTION_WORDS = ("what", "how", "why", "when", "where", "who", "which", "can", "does", "is", "are")
GENERIC_ANCHOR_TEXT = {"click here", "here", "read more", "learn more", "this link", "link", "more"}
EMAIL_RE = re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}")
PHONE_RE = re.compile(r"(\+?\d{1,3}[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}")


def _soup(html: str | None) -> BeautifulSoup | None:
    return BeautifulSoup(html, "html.parser") if html else None


def _all_page_soups(site: SiteData) -> list[BeautifulSoup]:
    soups = []
    if site.homepage.text:
        soups.append(_soup(site.homepage.text))
    for page in site.extra_pages.values():
        if page.text:
            soups.append(_soup(page.text))
    return [s for s in soups if s is not None]


def _is_question_header(text: str) -> bool:
    text = text.strip()
    if text.endswith("?"):
        return True
    first_word = text.split(" ", 1)[0].lower() if text else ""
    return first_word in QUESTION_WORDS


def run_checks(site: SiteData) -> dict[str, CheckResult]:
    home_soup = _soup(site.homepage.text)
    all_soups = _all_page_soups(site)
    results: dict[str, CheckResult] = {}

    if home_soup is None:
        # Homepage fetch failed entirely — every html_parser check is unanswerable.
        skip_ids = [
            "question_formatted_headers", "faq_block_presence", "multimedia_support",
            "canonical_tag_correctness", "onpage_source_attribution", "changelog_presence",
            "anchor_text_descriptiveness", "navigation_clarity", "breadcrumb_presence_accuracy",
            "author_bio_credentials", "about_team_page_depth", "contact_info_address",
            "privacy_policy_terms_presence", "tldr_summary_presence", "editorial_fact_check_disclosure",
        ]
        return {cid: CheckResult.skip(cid, "homepage fetch failed") for cid in skip_ids}

    # --- question_formatted_headers ---
    headers = [h.get_text() for h in home_soup.find_all(["h2", "h3"])]
    question_count = sum(1 for h in headers if _is_question_header(h))
    results["question_formatted_headers"] = CheckResult(
        check_id="question_formatted_headers",
        raw_value=(question_count / len(headers)) if headers else 0.0,
        evidence={"headers": headers, "question_count": question_count},
    )

    # --- faq_block_presence --- (heuristic: an element flagged faq, or ≥3 clustered question-like headers)
    faq_element = home_soup.find(attrs={"class": re.compile("faq", re.I)}) or home_soup.find(
        attrs={"id": re.compile("faq", re.I)}
    )
    faq_present = bool(faq_element) or question_count >= 3
    results["faq_block_presence"] = CheckResult(
        check_id="faq_block_presence",
        raw_value=faq_present,
        evidence={"faq_element_found": bool(faq_element), "question_header_count": question_count},
    )

    # --- multimedia_support ---
    images = home_soup.find_all("img")
    images_with_alt = [i for i in images if (i.get("alt") or "").strip()]
    results["multimedia_support"] = CheckResult(
        check_id="multimedia_support",
        raw_value=(len(images_with_alt) / len(images)) if images else 1.0,
        evidence={"total_images": len(images), "with_alt": len(images_with_alt)},
    )

    # --- canonical_tag_correctness --- (ratio across all fetched pages)
    correct = 0
    for s in all_soups:
        tag = s.find("link", rel="canonical")
        if tag and tag.get("href") and site.domain in tag["href"]:
            correct += 1
    results["canonical_tag_correctness"] = CheckResult(
        check_id="canonical_tag_correctness",
        raw_value=(correct / len(all_soups)) if all_soups else 0.0,
        evidence={"pages_checked": len(all_soups), "correct": correct},
    )

    # --- onpage_source_attribution ---
    byline = home_soup.find(attrs={"class": re.compile("author|byline", re.I)}) or home_soup.find(
        attrs={"itemprop": "author"}
    )
    results["onpage_source_attribution"] = CheckResult(
        check_id="onpage_source_attribution", raw_value=bool(byline), evidence={"found": bool(byline)}
    )

    # --- changelog_presence ---
    changelog_link = home_soup.find("a", string=re.compile("changelog", re.I)) or home_soup.find(
        "a", href=re.compile("changelog", re.I)
    )
    results["changelog_presence"] = CheckResult(
        check_id="changelog_presence", raw_value=bool(changelog_link), evidence={"found": bool(changelog_link)}
    )

    # --- anchor_text_descriptiveness ---
    anchors = [a.get_text(strip=True) for a in home_soup.find_all("a") if a.get_text(strip=True)]
    descriptive = [a for a in anchors if a.lower() not in GENERIC_ANCHOR_TEXT]
    results["anchor_text_descriptiveness"] = CheckResult(
        check_id="anchor_text_descriptiveness",
        raw_value=(len(descriptive) / len(anchors)) if anchors else 1.0,
        evidence={"total_anchors": len(anchors), "descriptive": len(descriptive)},
    )

    # --- navigation_clarity ---
    nav = home_soup.find("nav")
    nav_links = nav.find_all("a") if nav else []
    results["navigation_clarity"] = CheckResult(
        check_id="navigation_clarity",
        raw_value=bool(nav and len(nav_links) >= 2),
        evidence={"nav_found": bool(nav), "link_count": len(nav_links)},
    )

    # --- breadcrumb_presence_accuracy ---
    breadcrumb = home_soup.find(attrs={"aria-label": re.compile("breadcrumb", re.I)}) or home_soup.find(
        attrs={"class": re.compile("breadcrumb", re.I)}
    )
    results["breadcrumb_presence_accuracy"] = CheckResult(
        check_id="breadcrumb_presence_accuracy", raw_value=bool(breadcrumb), evidence={"found": bool(breadcrumb)}
    )

    # --- author_bio_credentials ---
    bio = home_soup.find(attrs={"class": re.compile("author-bio|bio", re.I)})
    results["author_bio_credentials"] = CheckResult(
        check_id="author_bio_credentials", raw_value=bool(bio), evidence={"found": bool(bio)}
    )

    # --- about_team_page_depth --- (needs /about fetched at "fast" mode scope)
    about_page = site.extra_pages.get("/about")
    if about_page is None or not about_page.ok:
        results["about_team_page_depth"] = CheckResult.skip(
            "about_team_page_depth", "no /about page fetched or reachable"
        )
    else:
        about_soup = _soup(about_page.text)
        team_elements = about_soup.find_all(attrs={"class": re.compile("team|member", re.I)})
        results["about_team_page_depth"] = CheckResult(
            check_id="about_team_page_depth",
            raw_value=len(team_elements) >= 2,
            evidence={"team_element_count": len(team_elements)},
        )

    # --- contact_info_address --- (homepage + /contact if fetched)
    contact_page = site.extra_pages.get("/contact")
    contact_texts = [home_soup.get_text()]
    if contact_page and contact_page.text:
        contact_texts.append(_soup(contact_page.text).get_text())
    combined = " ".join(contact_texts)
    has_email = bool(EMAIL_RE.search(combined))
    has_phone = bool(PHONE_RE.search(combined))
    has_address_tag = any(s.find("address") for s in ([home_soup] + ([_soup(contact_page.text)] if contact_page and contact_page.text else [])))
    results["contact_info_address"] = CheckResult(
        check_id="contact_info_address",
        raw_value=has_email or has_phone or has_address_tag,
        evidence={"has_email": has_email, "has_phone": has_phone, "has_address_tag": has_address_tag},
    )

    # --- privacy_policy_terms_presence ---
    privacy_link = home_soup.find("a", string=re.compile("privacy", re.I)) or home_soup.find(
        "a", href=re.compile("privacy", re.I)
    )
    results["privacy_policy_terms_presence"] = CheckResult(
        check_id="privacy_policy_terms_presence",
        raw_value=bool(privacy_link),
        evidence={"found": bool(privacy_link)},
    )

    # --- tldr_summary_presence --- (only meaningful on long-form content; homepages
    # are rarely long-form, so this mostly matters once html_parser runs on article
    # pages too — evaluated here on whatever pages were fetched)
    word_count = len(home_soup.get_text(separator=" ", strip=True).split())
    summary_element = home_soup.find(attrs={"class": re.compile("tldr|summary", re.I)}) or home_soup.find(
        attrs={"id": re.compile("tldr|summary", re.I)}
    )
    if word_count < 800:
        results["tldr_summary_presence"] = CheckResult.skip(
            "tldr_summary_presence", "page is under 800 words — check doesn't apply"
        )
    else:
        results["tldr_summary_presence"] = CheckResult(
            check_id="tldr_summary_presence",
            raw_value=bool(summary_element),
            evidence={"word_count": word_count, "found": bool(summary_element)},
        )

    # --- editorial_fact_check_disclosure ---
    page_text = home_soup.get_text(separator=" ", strip=True).lower()
    disclosure_found = any(
        phrase in page_text
        for phrase in ("editorial policy", "fact-check", "fact check", "review process", "medically reviewed")
    )
    results["editorial_fact_check_disclosure"] = CheckResult(
        check_id="editorial_fact_check_disclosure",
        raw_value=disclosure_found,
        evidence={"found": disclosure_found},
    )

    return results
