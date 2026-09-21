"""Regex/formula-based checks — no HTTP beyond what crawler.py already fetched, no
LLM, no learned model.
"""

import re

from bs4 import BeautifulSoup

from open_aeo.audit.engines.base import CheckResult
from open_aeo.audit.engines.crawler import SiteData

AI_CRAWLERS = ["GPTBot", "ClaudeBot", "PerplexityBot", "Google-Extended"]

VOWEL_GROUPS_RE = re.compile(r"[aeiouyAEIOUY]+")
SENTENCE_SPLIT_RE = re.compile(r"[.!?]+")
WORD_RE = re.compile(r"[A-Za-z']+")


def _count_syllables(word: str) -> int:
    groups = VOWEL_GROUPS_RE.findall(word)
    count = len(groups)
    if word.lower().endswith("e") and count > 1:
        count -= 1
    return max(count, 1)


def _flesch_reading_ease(text: str) -> float | None:
    sentences = [s for s in SENTENCE_SPLIT_RE.split(text) if s.strip()]
    words = WORD_RE.findall(text)
    if not sentences or not words:
        return None
    syllables = sum(_count_syllables(w) for w in words)
    return 206.835 - 1.015 * (len(words) / len(sentences)) - 84.6 * (syllables / len(words))


def _disallows_bot(robots_txt: str, bot: str) -> bool:
    """True if robots.txt has a User-agent block for this bot with a blanket
    Disallow: / (a real per-path parser would be more precise; this catches the
    common accidental-full-block case the AI Readiness check cares about)."""
    pattern = re.compile(
        rf"user-agent:\s*{re.escape(bot)}\s*\n((?:(?!user-agent:).)*)",
        re.IGNORECASE | re.DOTALL,
    )
    match = pattern.search(robots_txt)
    if not match:
        return False  # no explicit rule for this bot = not blocked
    block = match.group(1)
    return bool(re.search(r"disallow:\s*/\s*$", block, re.IGNORECASE | re.MULTILINE))


def run_checks(site: SiteData) -> dict[str, CheckResult]:
    results: dict[str, CheckResult] = {}

    if site.robots_txt.ok and site.robots_txt.text:
        blocked = [bot for bot in AI_CRAWLERS if _disallows_bot(site.robots_txt.text, bot)]
        allowed_count = len(AI_CRAWLERS) - len(blocked)
        results["ai_crawler_allowlist"] = CheckResult(
            check_id="ai_crawler_allowlist",
            raw_value=allowed_count / len(AI_CRAWLERS),
            evidence={"blocked_bots": blocked, "checked_bots": AI_CRAWLERS},
        )
    else:
        # No robots.txt at all means nothing is explicitly blocked.
        results["ai_crawler_allowlist"] = CheckResult(
            check_id="ai_crawler_allowlist",
            raw_value=1.0,
            evidence={"blocked_bots": [], "note": "no robots.txt found — nothing explicitly blocked"},
        )

    if site.homepage.text:
        soup = BeautifulSoup(site.homepage.text, "html.parser")
        for tag in soup(["script", "style", "noscript"]):
            tag.decompose()
        text = soup.get_text(separator=" ", strip=True)
        score = _flesch_reading_ease(text)
        if score is None:
            results["readability"] = CheckResult.skip("readability", "not enough text to score")
        else:
            results["readability"] = CheckResult(
                check_id="readability", raw_value=score, evidence={"flesch_reading_ease": score}
            )
    else:
        results["readability"] = CheckResult.skip("readability", "homepage fetch failed")

    return results
