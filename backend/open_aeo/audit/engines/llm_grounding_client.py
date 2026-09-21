"""Backs the Evidence & Citations category's LLM-grounding checks (citation_rate,
brand_mention_rate, competitor_share_of_voice).

Deliberately reuses the plain query helpers already built and tested in
open_aeo/agent/tools/citation_check.py (_query_gemini, _query_perplexity, etc.) instead
of re-implementing them — those functions are already ADK-independent (no
ToolContext), so importing them here doesn't pull in an ADK dependency. Same flagged
approximation applies: no official citation-tracking API exists for AI answer engines,
so this queries LLMs directly. See citation_check.py's module docstring for the full
reasoning.

Question generation mirrors the AEO Agent pipeline's question_discovery_agent (see
aeo_agent.py): grounded in the site's own crawled content (reusing
_site_fetch.py's _extract_content_signals — shared with technical_scan.py and
competitor_research.py — rather than duplicating it) plus, when
resolvable, an independent Wikipedia summary (knowledge_graph_client.py's
fetch_wikipedia_extract — this path has real sameAs evidence from schema_parser
available, unlike the AEO Agent pipeline, so it can use the full confidence-tiered
resolution). Explicitly instructed not to name the company/domain/competitors in the
generated questions. A question that already names the company can't test whether it
comes up on its own merits — asking "how does Acme compare to X" and then checking
whether the answer mentions "Acme" tests reading comprehension, not discoverability.
"""

from open_aeo import evidence_log
from open_aeo.agent.tools.citation_check import (
    _competitor_mentions,
    _mentions,
    _query_anthropic,
    _query_gemini,
    _query_perplexity,
)
from open_aeo.agent.tools._site_fetch import _extract_content_signals
from open_aeo.audit.engines.base import CheckResult
from open_aeo.audit.engines.crawler import SiteData
from open_aeo.audit.engines.knowledge_graph_client import fetch_wikipedia_extract
from open_aeo.config import ENABLED_ENGINES, GOOGLE_API_KEY

MODEL = "gemini-flash-latest"
DEFAULT_QUESTION_COUNT = 6
GROUNDED_CAPABLE_ENGINES = {"gemini", "perplexity"}
CHECK_IDS = ["citation_rate", "brand_mention_rate", "competitor_share_of_voice"]
WIKIPEDIA_EXTRACT_MAX_CHARS = 800


def _generate_buyer_questions(
    company_name: str,
    company_domain: str,
    competitors: list[str],
    site: SiteData | None = None,
    same_as: list[str] | None = None,
    count: int = DEFAULT_QUESTION_COUNT,
) -> list[str]:
    if not GOOGLE_API_KEY:
        return []

    content_signals = {}
    if site is not None and site.homepage.text:
        from bs4 import BeautifulSoup

        content_signals = _extract_content_signals(BeautifulSoup(site.homepage.text, "html.parser"))

    try:
        wikipedia_extract = fetch_wikipedia_extract(company_name, company_domain, same_as)
    except Exception:  # noqa: BLE001 - a Wikipedia lookup failure shouldn't block question generation
        wikipedia_extract = None
    if wikipedia_extract:
        content_signals = {**content_signals, "wikipedia_extract": wikipedia_extract[:WIKIPEDIA_EXTRACT_MAX_CHARS]}

    # Asking for JSON and parsing it (rather than "one question per line") is
    # deliberate: a plain-text response to a "first infer, then generate" prompt
    # reliably leaks the model's reasoning/headers as extra lines, which a naive
    # line-splitter would misparse as questions — confirmed live against a real
    # site before landing this. A JSON object has an unambiguous boundary for
    # "the questions" vs. everything else the model might write.
    if content_signals:
        prompt = (
            f"Crawled site content for this domain: {content_signals}\n\n"
            "First, infer what this business does — the problem it solves, its "
            "product category, and realistic use cases — based on that crawled "
            "content (page title, meta description, visible text excerpt) and, when "
            "present, the wikipedia_extract field (an independent third-party "
            "summary — weight it at least as heavily as the site's own "
            "self-description, since it isn't marketing copy).\n\n"
            f"Then generate {count} realistic questions a prospective buyer would ask "
            "an AI assistant while researching this problem space or product "
            "category — comparison, best-of-category, problem-first, and "
            "feature-specific phrasings. These must read like organic questions a "
            f"real buyer would type — do NOT mention '{company_name}', "
            f"'{company_domain}', or any of its competitors "
            f"({', '.join(competitors) or 'none named'}) in any question.\n\n"
            'Respond with ONLY a JSON object, no other text: {"questions": [string, ...]}'
        )
    else:
        # No usable crawled content (homepage fetch failed) — fall back to the
        # domain-free pattern without content grounding, still never naming the
        # company so the resulting questions stay a genuine discoverability test.
        prompt = (
            f"Generate {count} realistic questions a prospective buyer would ask an "
            f"AI assistant while researching the product category that '{company_domain}' "
            f"competes in (competitors: {', '.join(competitors) or 'none named'}), "
            f"without ever naming '{company_name}', '{company_domain}', or any "
            "competitor in the question itself.\n\n"
            'Respond with ONLY a JSON object, no other text: {"questions": [string, ...]}'
        )

    try:
        import json as jsonlib

        from open_aeo.gemini_client import get_gemini_client

        client = get_gemini_client(GOOGLE_API_KEY)
        response = client.models.generate_content(model=MODEL, contents=prompt)
        raw = (response.text or "").strip()
        if raw.startswith("```"):
            raw = raw.strip("`").removeprefix("json").strip()
        questions = jsonlib.loads(raw).get("questions", [])
        return [q.strip() for q in questions if q.strip()][:count]
    except Exception:  # noqa: BLE001 - question generation failing shouldn't crash the audit
        return []


def run_checks(
    company_name: str,
    company_domain: str,
    competitors: list[str],
    site: SiteData | None = None,
    same_as: list[str] | None = None,
    question_count: int = DEFAULT_QUESTION_COUNT,
) -> dict[str, CheckResult]:
    if not ENABLED_ENGINES:
        return {cid: CheckResult.skip(cid, "no LLM engine API keys configured") for cid in CHECK_IDS}

    questions = _generate_buyer_questions(company_name, company_domain, competitors, site, same_as, question_count)
    if not questions:
        return {cid: CheckResult.skip(cid, "buyer-question generation failed") for cid in CHECK_IDS}

    findings = []
    for question in questions:
        if "gemini" in ENABLED_ENGINES:
            try:
                text, cited_urls = _query_gemini(question)
                for url in cited_urls:
                    evidence_log.record(url, f"cited by gemini (Google Search grounding) for: {question[:100]}", "cited in grounded response")
                findings.append(
                    {
                        "engine": "gemini",
                        "question": question,
                        "mentioned": _mentions(text, company_name),
                        "cited": any(company_domain in url for url in cited_urls),
                        "competitor_mentioned": _competitor_mentions(text, competitors),
                        "cited_urls": cited_urls,
                    }
                )
            except Exception:  # noqa: BLE001
                pass
        if "perplexity" in ENABLED_ENGINES:
            try:
                text, citations = _query_perplexity(question)
                for url in citations:
                    evidence_log.record(url, f"cited by perplexity for: {question[:100]}", "cited in response")
                findings.append(
                    {
                        "engine": "perplexity",
                        "question": question,
                        "mentioned": _mentions(text, company_name),
                        "cited": any(company_domain in url for url in citations),
                        "competitor_mentioned": _competitor_mentions(text, competitors),
                        "cited_urls": citations,
                    }
                )
            except Exception:  # noqa: BLE001
                pass
        if "anthropic" in ENABLED_ENGINES:
            try:
                text = _query_anthropic(question)
                findings.append(
                    {
                        "engine": "anthropic",
                        "question": question,
                        "mentioned": _mentions(text, company_name),
                        "cited": False,
                        "competitor_mentioned": _competitor_mentions(text, competitors),
                    }
                )
            except Exception:  # noqa: BLE001
                pass

    if not findings:
        return {cid: CheckResult.skip(cid, "no grounding findings collected") for cid in CHECK_IDS}

    total = len(findings)
    mention_rate = sum(1 for f in findings if f["mentioned"]) / total

    grounded = [f for f in findings if f["engine"] in GROUNDED_CAPABLE_ENGINES]
    citation_rate = (sum(1 for f in grounded if f["cited"]) / len(grounded)) if grounded else 0.0

    brand_mentions = sum(1 for f in findings if f["mentioned"])
    competitor_mentions = sum(len(f["competitor_mentioned"]) for f in findings)
    denom = brand_mentions + competitor_mentions
    share_of_voice = (brand_mentions / denom) if denom else 0.0

    # This check's own config (evidence_citations.json's expected_value) documents the
    # bar as "at least a proportional share — 1/(competitors + 1)", not literal 100% —
    # a brand with 2 competitors tracked earning its fair 33% should score at parity
    # (100), not get penalized by score_linear() for not hitting 100% share of voice.
    # scoring_type="linear" (normalizer.py's score_linear) always maps raw_value
    # straight to a 0-100 score with no notion of competitor count, so that
    # normalization has to happen here, before the ratio is wrapped in a
    # CheckResult — raw_value must already be "how close to fair share" on a
    # 0.0-1.0 scale, per the same contract every other linear check's raw_value
    # follows. The literal, un-normalized share_of_voice is preserved in evidence
    # for anyone inspecting raw findings, since raw_value itself no longer is one.
    fair_share = 1.0 / (len(competitors) + 1)
    competitor_share_of_voice_score = min(1.0, share_of_voice / fair_share)

    evidence = {"questions": questions, "findings": findings}
    competitor_evidence = {
        **evidence,
        "share_of_voice": share_of_voice,
        "fair_share": fair_share,
        "competitor_count": len(competitors),
    }
    return {
        "citation_rate": CheckResult(check_id="citation_rate", raw_value=citation_rate, evidence=evidence),
        "brand_mention_rate": CheckResult(
            check_id="brand_mention_rate", raw_value=mention_rate, evidence=evidence
        ),
        "competitor_share_of_voice": CheckResult(
            check_id="competitor_share_of_voice",
            raw_value=competitor_share_of_voice_score,
            evidence=competitor_evidence,
        ),
    }
