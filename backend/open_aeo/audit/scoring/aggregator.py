"""Combines normalized check scores into category scores and an overall score,
exactly per docs/aeo-audit-framework.md §7:

    effective_weight = check_weight_within_category * confidence
    category_raw_score = Σ(raw_score * effective_weight) / Σ(effective_weight)
    category_score = clamp(category_raw_score - penalty + bonus, 0, 100)
    overall_score = Σ(category_score * category_weight / 100)

Skipped checks are excluded entirely (not scored as 0) — a category or overall score
computed with skipped checks folded in would misrepresent measured quality as poor
quality. If every check in a category was skipped, that category is marked
not_assessed and excluded from the overall score, renormalizing across the categories
that did get measured.
"""

from dataclasses import dataclass, field

from open_aeo.audit.config_loader import AuditConfig
from open_aeo.audit.engines.base import CheckResult
from open_aeo.audit.scoring.normalizer import compute_raw_score
from open_aeo.audit.scoring.penalty_bonus import bonus_earned, gate_cap, gate_triggered
from open_aeo.audit.scoring.thresholds import verdict
from open_aeo.audit.scoring.weighting import effective_weight


@dataclass
class CategoryScore:
    category_id: str
    category_name: str
    category_weight: float
    score: float
    verdict: str
    check_scores: dict[str, float] = field(default_factory=dict)
    skipped_checks: list[str] = field(default_factory=list)
    gated: bool = False
    bonus_applied: float = 0.0
    not_assessed: bool = False


@dataclass
class AuditScore:
    overall_score: float
    overall_verdict: str
    category_scores: dict[str, CategoryScore]
    not_assessed_categories: list[str]


def score_category(category_def: dict, check_results: dict[str, CheckResult]) -> CategoryScore:
    weighted_sum = 0.0
    weight_sum = 0.0
    check_scores: dict[str, float] = {}
    skipped: list[str] = []
    gated = False
    cap_value = 100.0
    bonus_total = 0.0

    for check_def in category_def["checks"]:
        cid = check_def["id"]
        result = check_results.get(cid)
        if result is None or result.skipped:
            skipped.append(cid)
            continue

        raw_score = compute_raw_score(check_def, result.raw_value)
        check_scores[cid] = raw_score

        if gate_triggered(check_def, raw_score):
            gated = True
            cap_value = min(cap_value, gate_cap(check_def))

        if check_def.get("bonus"):
            bonus_total += bonus_earned(check_def, raw_score)
            continue  # bonus checks don't count toward the weighted-average denominator

        w = effective_weight(check_def, result.confidence)
        weighted_sum += raw_score * w
        weight_sum += w

    not_assessed = weight_sum == 0.0 and bonus_total == 0.0
    if not_assessed:
        return CategoryScore(
            category_id=category_def["id"],
            category_name=category_def["name"],
            category_weight=category_def["weight"],
            score=0.0,
            verdict="not_assessed",
            check_scores=check_scores,
            skipped_checks=skipped,
            not_assessed=True,
        )

    category_raw_score = (weighted_sum / weight_sum) if weight_sum > 0 else 0.0
    score = category_raw_score + bonus_total
    if gated:
        score = min(score, cap_value)
    score = max(0.0, min(100.0, score))

    return CategoryScore(
        category_id=category_def["id"],
        category_name=category_def["name"],
        category_weight=category_def["weight"],
        score=score,
        verdict=verdict(score),
        check_scores=check_scores,
        skipped_checks=skipped,
        gated=gated,
        bonus_applied=bonus_total,
    )


def score_audit(config: AuditConfig, check_results: dict[str, CheckResult]) -> AuditScore:
    category_scores: dict[str, CategoryScore] = {}
    weighted_sum = 0.0
    weight_sum = 0.0
    not_assessed: list[str] = []

    for category_def in config.categories:
        cs = score_category(category_def, check_results)
        category_scores[cs.category_id] = cs
        if cs.not_assessed:
            not_assessed.append(cs.category_id)
            continue
        weighted_sum += cs.score * category_def["weight"]
        weight_sum += category_def["weight"]

    overall = (weighted_sum / weight_sum) if weight_sum > 0 else 0.0
    overall = max(0.0, min(100.0, overall))

    return AuditScore(
        overall_score=overall,
        overall_verdict=verdict(overall),
        category_scores=category_scores,
        not_assessed_categories=not_assessed,
    )
