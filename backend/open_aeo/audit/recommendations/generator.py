"""Turns scored, sub-threshold checks into recommendations (§8): every check scoring
below "Pass — Good" (70) gets root_cause/business_impact/how_to_fix/estimated_effort
from its config-declared recommendation_template, plus two computed fields —
expected_score_gain and expected_ai_visibility_gain — derived from the check's actual
measured score, not templated text.

Skipped checks never generate a recommendation: there's no evidence a fix is even
needed, and "the audit engine doesn't implement this yet" is not a finding about the
site being audited.
"""

from dataclasses import dataclass

from open_aeo.audit.config_loader import AuditConfig
from open_aeo.audit.engines.base import CheckResult
from open_aeo.audit.scoring.aggregator import CategoryScore
from open_aeo.audit.scoring.weighting import effective_weight

RECOMMENDATION_THRESHOLD = 70.0
SEVERITY_VISIBILITY_GAIN = {"critical": "High", "high": "High", "medium": "Medium", "low": "Low"}
SEVERITY_RANK = {"critical": 0, "high": 1, "medium": 2, "low": 3}


@dataclass
class Recommendation:
    check_id: str
    category_id: str
    title: str
    severity: str
    score: float
    root_cause: str
    business_impact: str
    how_to_fix: str
    estimated_effort: str
    expected_score_gain_check: float
    expected_category_score_gain: float
    expected_ai_visibility_gain: str


def _category_effective_weight_total(category_def: dict, check_results: dict[str, CheckResult]) -> float:
    total = 0.0
    for check_def in category_def["checks"]:
        if check_def.get("bonus"):
            continue
        result = check_results.get(check_def["id"])
        if result is None or result.skipped:
            continue
        total += effective_weight(check_def, result.confidence)
    return total


def generate_recommendations(
    config: AuditConfig,
    check_results: dict[str, CheckResult],
    category_scores: dict[str, CategoryScore],
    threshold: float = RECOMMENDATION_THRESHOLD,
) -> list[Recommendation]:
    recommendations: list[Recommendation] = []

    for category_def in config.categories:
        cat_score = category_scores.get(category_def["id"])
        if cat_score is None or cat_score.not_assessed:
            continue

        total_weight = _category_effective_weight_total(category_def, check_results)

        for check_def in category_def["checks"]:
            cid = check_def["id"]
            result = check_results.get(cid)
            if result is None or result.skipped:
                continue

            raw_score = cat_score.check_scores.get(cid)
            if raw_score is None or raw_score >= threshold:
                continue

            template = check_def.get("recommendation_template", {})
            score_gain_check = round(100.0 - raw_score, 1)

            if check_def.get("bonus"):
                category_gain = 0.0  # bonus checks don't participate in the weighted average
            else:
                w = effective_weight(check_def, result.confidence)
                category_gain = round((score_gain_check * w / total_weight), 1) if total_weight else 0.0

            recommendations.append(
                Recommendation(
                    check_id=cid,
                    category_id=category_def["id"],
                    title=check_def["description"],
                    severity=check_def["severity"],
                    score=raw_score,
                    root_cause=template.get("root_cause", ""),
                    business_impact=template.get("business_impact", ""),
                    how_to_fix=template.get("how_to_fix", ""),
                    estimated_effort=template.get("estimated_effort", "M"),
                    expected_score_gain_check=score_gain_check,
                    expected_category_score_gain=category_gain,
                    expected_ai_visibility_gain=SEVERITY_VISIBILITY_GAIN.get(check_def["severity"], "Medium"),
                )
            )

    recommendations.sort(key=lambda r: (SEVERITY_RANK.get(r.severity, 9), -r.expected_category_score_gain))
    return recommendations
