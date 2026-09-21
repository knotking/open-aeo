"""LLM-judged checks — the one non-deterministic engine, hence its lower
`confidence_default` values in config versus the regex/schema-parser engines.

Uses the same google-genai client already proven in
open_aeo/agent/tools/citation_check.py. If no GOOGLE_API_KEY is configured, every check
here is skipped rather than silently scored — an unmeasured check is honest; a fake
default score is not.

Three entry points:
  - run_checks: the original 2 Fast-tier checks (direct_answer_opening,
    definition_clarity), one small prompt against homepage text.
  - run_full_tier_content_checks: the 6 Full-tier checks answerable from the site's
    own crawled content alone, batched into a single prompt/response so 6 checks cost
    one LLM call, not six.
  - run_reddit_sentiment_check: the 7th Full-tier check, kept separate because its
    input isn't page content — it's reddit_client's own evidence (the actual mention
    texts found), so it can only run after reddit_client has, and depends_on that
    check in config accordingly.
"""

import json as jsonlib

from open_aeo.audit.engines.base import CheckResult
from open_aeo.audit.engines.crawler import SiteData
from open_aeo.config import GOOGLE_API_KEY

MODEL = "gemini-flash-latest"
TEXT_EXCERPT_MAX_CHARS = 1500
FULL_TIER_TEXT_EXCERPT_MAX_CHARS = 4000

CHECK_IDS = ["direct_answer_opening", "definition_clarity"]

FULL_TIER_CONTENT_CHECK_IDS = [
    "content_licensing_clarity",
    "query_intent_coverage_breadth",
    "content_depth_vs_complexity",
    "original_data_examples",
    "verifiable_reviews_testimonials",
    "stale_content_detection",
]
QUERY_INTENT_TARGET = 3  # "≥3 distinct sub-intents" per the check's expected_value

PROMPT_TEMPLATE = """You are auditing a webpage's opening content for AI-search readiness.

Homepage text (first ~1500 characters):
---
{text}
---

Answer both questions about this text and respond with ONLY a JSON object, no other text:

1. "direct_answer_opening": true if the first ~100 words directly state what this \
page/product/company is or does, in a clear declarative sentence — false if it opens \
with marketing framing, a slogan, or vague context-setting before getting to the point.

2. "definition_clarity": true if there's a single clear sentence near the top that \
defines the core subject in plain language — false if the core term/subject is never \
explicitly defined.

Respond with exactly this JSON shape:
{{"direct_answer_opening": true or false, "definition_clarity": true or false}}"""

FULL_TIER_PROMPT_TEMPLATE = """You are auditing a website's content for AI-search/citation readiness. \
Below is text crawled from the site (homepage plus any of /about, /contact, /privacy that exist).

Site content:
---
{text}
---

Judge the following 6 things about this content and respond with ONLY a JSON object, no other text:

1. "content_licensing_clarity": {{"present": true or false}} — true only if there's an \
explicit, unambiguous statement about whether/how AI systems may use or train on this \
site's content (in either direction — permissive or restrictive). Silence doesn't count.

2. "query_intent_coverage_breadth": {{"distinct_subintents": <int>, "examples": [<string>, ...]}} \
— how many genuinely distinct realistic sub-questions/angles on its core topic this content \
addresses (not just one narrow angle). List up to 5 short example sub-intents found.

3. "content_depth_vs_complexity": {{"appropriateness_score": <int 0-100>}} — 100 means the \
content's length/detail is well-matched to its topic (neither padded with filler nor too \
thin to be useful); lower scores for content that's padded, or too thin.

4. "original_data_examples": {{"major_claims_count": <int>, "backed_claims_count": <int>}} \
— count the major factual/value claims made, and how many are backed by original data, a \
concrete example, or specific evidence (not just an unsupported assertion).

5. "verifiable_reviews_testimonials": {{"has_testimonials": true or false, "sourced": true or false}} \
— does the content include customer reviews/testimonials, and if so are they attributed to a \
real, verifiable source (e.g. a named person, company, or linked review platform) rather than \
anonymous/unsourced quotes?

6. "stale_content_detection": {{"stale_references_count": <int>, "examples": [<string>, ...]}} \
— count references to statistics, version numbers, dates, or examples that read as outdated \
given the site's own apparent context (e.g. a stat clearly years old, a deprecated product \
version). List up to 3 short examples found.

Respond with exactly this JSON shape:
{{"content_licensing_clarity": {{"present": bool}}, "query_intent_coverage_breadth": {{"distinct_subintents": int, "examples": [string]}}, "content_depth_vs_complexity": {{"appropriateness_score": int}}, "original_data_examples": {{"major_claims_count": int, "backed_claims_count": int}}, "verifiable_reviews_testimonials": {{"has_testimonials": bool, "sourced": bool}}, "stale_content_detection": {{"stale_references_count": int, "examples": [string]}}}}"""

REDDIT_SENTIMENT_PROMPT_TEMPLATE = """You are judging the sentiment of organic Reddit mentions of a brand.

Mentions found (title + post text, up to {count}):
---
{text}
---

Respond with ONLY a JSON object, no other text:
{{"sentiment_score": <int 0-100>}}

Where 0 = uniformly, clearly negative sentiment toward the brand, 100 = uniformly positive, \
50 = neutral/mixed. Judge net sentiment across all mentions shown."""


def _visible_text(html: str | None) -> str:
    if not html:
        return ""
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    return soup.get_text(separator=" ", strip=True)


def _call_gemini_json(prompt: str) -> dict | None:
    from open_aeo.gemini_client import get_gemini_client

    try:
        client = get_gemini_client(GOOGLE_API_KEY)
        response = client.models.generate_content(model=MODEL, contents=prompt)
        raw = (response.text or "").strip()
        # Models sometimes wrap JSON in a markdown fence despite instructions.
        if raw.startswith("```"):
            raw = raw.strip("`").removeprefix("json").strip()
        return jsonlib.loads(raw)
    except Exception:  # noqa: BLE001 - a single LLM/parse failure shouldn't fail the whole audit
        return None


def run_checks(site: SiteData) -> dict[str, CheckResult]:
    if not GOOGLE_API_KEY:
        return {cid: CheckResult.skip(cid, "no GOOGLE_API_KEY configured") for cid in CHECK_IDS}

    if not site.homepage.text:
        return {cid: CheckResult.skip(cid, "homepage fetch failed") for cid in CHECK_IDS}

    text = _visible_text(site.homepage.text)[:TEXT_EXCERPT_MAX_CHARS]
    if not text.strip():
        return {cid: CheckResult.skip(cid, "no visible text found on homepage") for cid in CHECK_IDS}

    parsed = _call_gemini_json(PROMPT_TEMPLATE.format(text=text))
    if parsed is None:
        return {cid: CheckResult.skip(cid, "LLM classification failed") for cid in CHECK_IDS}

    return {
        "direct_answer_opening": CheckResult(
            check_id="direct_answer_opening",
            raw_value=bool(parsed.get("direct_answer_opening")),
            evidence={"excerpt": text[:300]},
        ),
        "definition_clarity": CheckResult(
            check_id="definition_clarity",
            raw_value=bool(parsed.get("definition_clarity")),
            evidence={"excerpt": text[:300]},
        ),
    }


def run_full_tier_content_checks(site: SiteData) -> dict[str, CheckResult]:
    if not GOOGLE_API_KEY:
        return {cid: CheckResult.skip(cid, "no GOOGLE_API_KEY configured") for cid in FULL_TIER_CONTENT_CHECK_IDS}

    pages_text = [_visible_text(site.homepage.text)]
    for fr in site.extra_pages.values():
        if fr.text:
            pages_text.append(_visible_text(fr.text))
    text = " ".join(t for t in pages_text if t.strip())[:FULL_TIER_TEXT_EXCERPT_MAX_CHARS]

    if not text.strip():
        return {cid: CheckResult.skip(cid, "no visible site content found") for cid in FULL_TIER_CONTENT_CHECK_IDS}

    parsed = _call_gemini_json(FULL_TIER_PROMPT_TEMPLATE.format(text=text))
    if parsed is None:
        return {cid: CheckResult.skip(cid, "LLM classification failed") for cid in FULL_TIER_CONTENT_CHECK_IDS}

    licensing = parsed.get("content_licensing_clarity", {})
    intent = parsed.get("query_intent_coverage_breadth", {})
    depth = parsed.get("content_depth_vs_complexity", {})
    original = parsed.get("original_data_examples", {})
    testimonials = parsed.get("verifiable_reviews_testimonials", {})
    stale = parsed.get("stale_content_detection", {})

    major_claims = int(original.get("major_claims_count") or 0)
    backed_claims = int(original.get("backed_claims_count") or 0)
    original_ratio = min(1.0, backed_claims / major_claims) if major_claims > 0 else 0.0

    distinct_subintents = int(intent.get("distinct_subintents") or 0)

    return {
        "content_licensing_clarity": CheckResult(
            check_id="content_licensing_clarity",
            raw_value=bool(licensing.get("present")),
            evidence={"excerpt": text[:300]},
            confidence=0.7,
        ),
        "query_intent_coverage_breadth": CheckResult(
            check_id="query_intent_coverage_breadth",
            raw_value=min(1.0, distinct_subintents / QUERY_INTENT_TARGET),
            evidence={"distinct_subintents": distinct_subintents, "examples": intent.get("examples", [])},
            confidence=0.65,
        ),
        "content_depth_vs_complexity": CheckResult(
            check_id="content_depth_vs_complexity",
            raw_value=max(0.0, min(1.0, int(depth.get("appropriateness_score") or 0) / 100)),
            evidence={"appropriateness_score": depth.get("appropriateness_score")},
            confidence=0.65,
        ),
        "original_data_examples": CheckResult(
            check_id="original_data_examples",
            raw_value=original_ratio,
            evidence={"major_claims_count": major_claims, "backed_claims_count": backed_claims},
            confidence=0.65,
        ),
        "verifiable_reviews_testimonials": CheckResult(
            check_id="verifiable_reviews_testimonials",
            raw_value=bool(testimonials.get("has_testimonials")) and bool(testimonials.get("sourced")),
            evidence=testimonials,
            confidence=0.65,
        ),
        "stale_content_detection": CheckResult(
            check_id="stale_content_detection",
            raw_value=int(stale.get("stale_references_count") or 0),
            evidence={"stale_references_count": stale.get("stale_references_count"), "examples": stale.get("examples", [])},
            confidence=0.6,
        ),
    }


def run_reddit_sentiment_check(mentions: list[dict] | None) -> CheckResult:
    check_id = "reddit_sentiment"
    if not GOOGLE_API_KEY:
        return CheckResult.skip(check_id, "no GOOGLE_API_KEY configured")
    if not mentions:
        return CheckResult.skip(check_id, "no organic Reddit mentions to analyze sentiment on")

    excerpts = [f"- {m.get('title', '')}: {m.get('selftext', '')}".strip()[:400] for m in mentions[:10]]
    text = "\n".join(excerpts)

    parsed = _call_gemini_json(REDDIT_SENTIMENT_PROMPT_TEMPLATE.format(count=len(excerpts), text=text))
    if parsed is None:
        return CheckResult.skip(check_id, "LLM classification failed")

    score = max(0, min(100, int(parsed.get("sentiment_score") or 50)))
    return CheckResult(
        check_id=check_id,
        raw_value=score / 100,
        evidence={"mentions_analyzed": len(excerpts), "sentiment_score": score},
        confidence=0.7,
    )
