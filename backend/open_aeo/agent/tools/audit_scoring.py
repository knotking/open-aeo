"""Deterministic scoring over the raw findings — no LLM involved in this module's
own logic, pure aggregation, easy to unit test with fixed inputs. brand_sentiment
is the one exception worth flagging: it aggregates a field (Finding.sentiment)
that citation_check.py already classified via an LLM call upstream — counting
values here stays deterministic, but the values being counted are not.
"""

from google.adk.tools.tool_context import ToolContext

# Engines capable of returning real citation URLs (as opposed to mention-only).
GROUNDED_CAPABLE_ENGINES = {"gemini", "perplexity"}


def _brand_sentiment(findings: list[dict]) -> dict:
    classified = [f["sentiment"] for f in findings if f.get("sentiment")]
    total = len(classified)
    positive = classified.count("positive")
    neutral = classified.count("neutral")
    negative = classified.count("negative")
    if not total:
        return {
            "positive_pct": 0.0, "neutral_pct": 0.0, "negative_pct": 0.0, "classified_count": 0,
            "positive_count": 0, "neutral_count": 0, "negative_count": 0,
        }
    return {
        "positive_pct": round(positive / total, 4),
        "neutral_pct": round(neutral / total, 4),
        "negative_pct": round(negative / total, 4),
        "classified_count": total,
        # Exact counts alongside the rounded percentages — a report can show
        # "3 of 10" rather than backing a count out of a rounded percentage,
        # which would drift for anything but the exact denominators tested so far.
        "positive_count": positive,
        "neutral_count": neutral,
        "negative_count": negative,
    }


def _visibility_leaderboard(findings: list[dict], company_name: str, competitors: list[str], total: int) -> list[dict]:
    """Ranks the brand against every tracked competitor by mention share — the same
    "1. YourBrand — 7.2%" leaderboard shape Profound's AEO snapshot leads with.
    competitors is the input roster (see agent/run.py), not just the ones that
    happened to get mentioned, so a competitor with zero mentions still ranks last
    at 0% rather than being silently dropped."""
    if not total or not company_name:
        return []

    brand_pct = sum(1 for f in findings if f["brand_mentioned"]) / total
    rows = [{"name": company_name, "is_brand": True, "visibility_pct": round(brand_pct, 4)}]
    for competitor in competitors:
        mentions = sum(1 for f in findings if competitor in f.get("competitor_mentioned", []))
        rows.append({"name": competitor, "is_brand": False, "visibility_pct": round(mentions / total, 4)})

    rows.sort(key=lambda r: r["visibility_pct"], reverse=True)
    return rows


def compute_scores(tool_context: ToolContext) -> dict:
    findings = tool_context.state["audit_findings"]
    company_name = tool_context.state.get("company_name", "")
    competitors = tool_context.state.get("competitors", [])

    total = len(findings)
    brand_mentions = sum(1 for f in findings if f["brand_mentioned"])
    discoverability = brand_mentions / total if total else 0.0

    grounded = [f for f in findings if f["engine"] in GROUNDED_CAPABLE_ENGINES]
    grounded_total = len(grounded)
    cited_count = sum(1 for f in grounded if f["brand_cited"])
    citation_rate = cited_count / grounded_total if grounded_total else 0.0

    competitor_mentions = sum(len(f["competitor_mentioned"]) for f in findings)
    authority_denom = brand_mentions + competitor_mentions
    authority = brand_mentions / authority_denom if authority_denom else 0.0

    scores = {
        "discoverability": round(discoverability, 4),
        # Raw counts behind each percentage — lets a report say "3 of 10" instead
        # of just "30%", so a stark 0% reads as "0 of 10 tested" rather than an
        # unexplained abstract number.
        "discoverability_count": brand_mentions,
        "discoverability_total": total,
        "citation_rate": round(citation_rate, 4),
        "citation_count": cited_count,
        "citation_total": grounded_total,
        "authority": round(authority, 4),
        "authority_count": brand_mentions,
        "authority_total": authority_denom,
        "brand_sentiment": _brand_sentiment(findings),
        "visibility_leaderboard": _visibility_leaderboard(findings, company_name, competitors, total),
        "total_findings": total,
    }
    tool_context.state["audit_scores"] = scores
    return scores
