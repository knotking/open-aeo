"""Generates Open AEO's flagship AEO report — one LLM call, once per completed run,
synthesizing every signal the pipeline already collected (citation findings, the
Audit Framework's 80 checks, the visibility leaderboard, Reddit mentions) into a
single executive-decision-oriented analysis. Replaces the old deterministic
Metrics/Highlights/Detailed-data report structure entirely (see
open_aeo/reporting/templates/agent_run.html) — this is the one place in the AEO
pipeline where an LLM is asked to *reason across* already-computed evidence and
make a judgment call, rather than just classify one small excerpt the way
sentiment_scoring.py does.

Grounding note: the prompt is explicitly told which figures in the evidence
payload are precomputed/trustworthy (summary, narrative_summary, deltas,
visibility_leaderboard all come straight out of audit_scoring.py's deterministic
aggregation) so it can quote them directly rather than re-deriving percentages
from raw findings and risking arithmetic drift.

Same "never fail the run over an LLM judgment call" philosophy as
sentiment_scoring.py: a failure here (bad JSON, API error, missing API key)
returns None, and open_aeo/agent/run.py continues to completion without a
generated analyst_report rather than marking the whole scan failed.
"""

import json

from google.genai import types
from pydantic import BaseModel, Field

from open_aeo.config import GOOGLE_API_KEY

ANALYST_MODEL = "gemini-flash-latest"


class DimensionScore(BaseModel):
    score: int = Field(ge=0, le=100)
    explanation: str


class AIVisibility(BaseModel):
    brand_visibility_pct: int = Field(ge=0, le=100)
    citation_rate_pct: int = Field(ge=0, le=100)
    citation_share_pct: int = Field(ge=0, le=100)
    competitor_benchmark_name: str
    competitor_benchmark_score: int = Field(ge=0, le=100)
    whats_happening: str


class Gap(BaseModel):
    title: str
    why_it_matters: str
    evidence: str


class Opportunity(BaseModel):
    rank: int
    action: str
    impact: str
    effort: str
    why: str
    do_this: str


class LosingQuestion(BaseModel):
    question: str
    who_wins_today: str
    why: str


class ThirtyDayPlan(BaseModel):
    fix: str
    create: str
    build: str


class AeoAnalystReport(BaseModel):
    overall_score: int = Field(ge=0, le=100)
    retrieval: DimensionScore
    intent_coverage: DimensionScore
    evidence_strength: DimensionScore
    content_integrity: DimensionScore
    freshness: DimensionScore
    ai_visibility: AIVisibility
    biggest_gaps: list[Gap]
    top_opportunities: list[Opportunity]
    losing_questions: list[LosingQuestion]
    thirty_day_plan: ThirtyDayPlan


_SYSTEM_PROMPT = """You are Open AEO's AEO Visibility Analyst.

Your job is NOT to produce a comprehensive SEO or technical audit.

Your job is to answer one executive question:

"Why is this brand winning or losing visibility in AI answers, and what are the \
highest-impact actions it should take next?"

Analyze the supplied evidence bundle (website, AI-answer-engine citation findings, \
competitor data, technical audit results, and content evidence). Organize ALL \
findings into exactly five dimensions:

1. Retrieval — Can AI find your content? Evaluate discoverability, crawlability, \
robots.txt/sitemap, structured data, page accessibility, technical retrieval \
barriers. Do NOT report these as separate audit checks — synthesize into one score \
and explanation.

2. Intent Coverage — Do you answer key buyer questions? Evaluate unanswered \
prompts, competitor-owned prompts, missing comparison content, missing \
category/product questions, informational vs. commercial intent gaps.

3. Evidence Strength — Is your content credible? Evaluate direct/third-party \
citations, citation diversity, authoritative references, expert/author signals, \
original research, external validation, competitor citation advantage.

4. Content Integrity — Is your content original & safe? Evaluate factual clarity, \
conflicting information, unsupported claims, duplicated/generic content, \
brand/entity ambiguity, hallucination risk.

5. Freshness — Is your content fresh? Evaluate publication/update dates, stale \
product information, outdated statistics, current pricing/specs, update frequency.

SCORING: each dimension 0-100, plus one weighted overall_score (0-100). For every \
score, a maximum one-sentence explanation of what's driving it.

IMPORTANT REPORTING RULES:
1. Keep it extremely concise and decision-oriented — an executive should \
understand the whole situation within two minutes.
2. Never dump the raw audit checklist — technical findings are supporting \
evidence, not the report structure.
3. Exactly 3 biggest_gaps and exactly 3 top_opportunities, ranked by impact — no \
more, no fewer.
4. Distinguish "mentioned" (AI talks about the brand) from "cited" (AI uses the \
brand's domain as a source) throughout.
5. Use real competitor and prompt-level evidence from the bundle wherever \
available — never invent a competitor, a citation, or a prompt that isn't in the \
evidence.
6. Do not recommend something merely because it's technically missing — only \
recommend it when there's a credible connection to AI visibility.
7. Combine related technical fixes into one recommendation rather than listing \
each separately (e.g. one "Strengthen machine-readable authority" action, not five \
separate schema-type recommendations).
8. Up to 5 losing_questions — the most commercially important prompts (evaluation, \
comparison, purchase, adoption) where a competitor is mentioned/cited and this \
brand is not. If fewer than 5 genuinely qualify, return only the ones that \
actually do — do not pad with low-stakes prompts.
9. Every recommendation should implicitly answer "if we fix this, why should AI \
visibility improve?"
10. Avoid jargon unless necessary.

Evidence bundle fields you can trust as precomputed and accurate — quote them \
directly rather than recalculating from the raw findings list: `summary` \
(discoverability/citation_rate/authority/brand_sentiment/visibility_leaderboard, \
each already computed deterministically), `narrative_summary` (a same-run \
auto-generated restatement of the headline numbers), and `deltas` (vs. the \
property's previous scan, when one exists — omit any "vs previous scan" framing \
if deltas is null, since that means this is the first scan for this property).

Return your analysis as JSON matching the provided response schema exactly. Field \
mapping: overall_score/retrieval/intent_coverage/evidence_strength/\
content_integrity/freshness are the five dimensions plus the weighted total; \
ai_visibility holds the visibility/citation stats and the "what's happening" \
narrative (max 3 sentences); biggest_gaps and top_opportunities are the ranked \
lists described above; losing_questions is the buyer-question comparison table; \
thirty_day_plan holds exactly one sentence each for fix/create/build."""


def _build_evidence_payload(run_id: int) -> dict | None:
    from open_aeo.reporting.data import build_agent_run_report

    report = build_agent_run_report(run_id, None)
    if report is None:
        return None

    # A curated subset of build_agent_run_report's dict, not the whole thing —
    # drops purely-presentational fields (generated_at) and, from the linked
    # Audit Framework section, the full per-check evidence blobs (kept to
    # check_id/score/verdict/skipped so the prompt stays proportioned to what an
    # executive reasoning pass actually needs, not a second copy of the 80-check
    # raw audit).
    audit = report.get("audit")
    condensed_audit = None
    if audit is not None:
        condensed_audit = {
            "mode": audit["mode"],
            "overall_score": audit["overall_score"],
            "overall_verdict": audit["overall_verdict"],
            "categories": [
                {
                    "category_id": c["id"],
                    "score": c["score"],
                    "verdict": c["verdict"],
                    "checks": [
                        {"check_id": chk["check_id"], "score": chk.get("score"), "skipped": chk.get("skipped")}
                        for chk in c["checks"]
                    ],
                }
                for c in audit["categories"]
            ],
            "recommendations": audit["recommendations"],
        }

    return {
        "company_name": report["company_name"],
        "company_domain": report["company_domain"],
        "competitors": report["competitors"],
        "engines": report["engines"],
        "summary": report["summary"],
        "narrative_summary": report["narrative_summary"],
        "deltas": report["deltas"],
        "citation_findings": report["citation_findings"],
        "recommendations": report["recommendations"],
        "reddit_mentions": report["reddit_mentions"],
        "audit_framework": condensed_audit,
    }


def generate_analyst_report(run_id: int) -> dict | None:
    """Returns the parsed AeoAnalystReport as a plain dict, or None if generation
    wasn't possible (no evidence yet, no API key, API failure, or a response that
    didn't validate against the schema) — never raises, per this module's
    docstring."""
    if not GOOGLE_API_KEY:
        return None

    payload = _build_evidence_payload(run_id)
    if payload is None:
        return None

    from open_aeo.gemini_client import get_gemini_client

    try:
        client = get_gemini_client(GOOGLE_API_KEY)
        response = client.models.generate_content(
            model=ANALYST_MODEL,
            contents=_SYSTEM_PROMPT + "\n\nEvidence bundle (JSON):\n" + json.dumps(payload, default=str),
            config=types.GenerateContentConfig(
                temperature=0.2,
                response_mime_type="application/json",
                response_schema=AeoAnalystReport,
            ),
        )
        _record_usage(run_id, response)
        parsed = response.parsed
        if parsed is None:
            parsed = AeoAnalystReport.model_validate_json(response.text or "")
        report = parsed.model_dump()
        # Belt-and-suspenders on the "exactly 3" / "up to 5" rules — a schema
        # constraint on list length doesn't reliably survive every model's JSON
        # mode, so enforce it here rather than trusting the prompt alone.
        report["biggest_gaps"] = report["biggest_gaps"][:3]
        report["top_opportunities"] = report["top_opportunities"][:3]
        report["losing_questions"] = report["losing_questions"][:5]
        return report
    except Exception:  # noqa: BLE001 - see module docstring: never fail the run over this
        return None


def _record_usage(run_id: int, response) -> None:
    try:
        from open_aeo.core import service

        meta = getattr(response, "usage_metadata", None)
        input_tokens = getattr(meta, "prompt_token_count", 0) or 0 if meta else 0
        output_tokens = getattr(meta, "candidates_token_count", 0) or 0 if meta else 0
        service.record_llm_usage(
            run_id=run_id, provider="gemini", model=ANALYST_MODEL, purpose="aeo_analyst",
            input_tokens=input_tokens, output_tokens=output_tokens,
        )
    except Exception:  # noqa: BLE001 - never fail generation over this
        pass
