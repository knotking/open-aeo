"""Confidence-weighted check weighting (§7): effective_weight = check_weight *
confidence, so a low-confidence measurement (e.g. an LLM classifier) contributes less
to its category's score than a deterministic one (e.g. schema parsing), without being
excluded outright.
"""


def effective_weight(check_def: dict, confidence: float | None) -> float:
    base_weight = check_def.get("check_weight_within_category", 0.5)
    conf = confidence if confidence is not None else check_def.get("confidence_default", 0.7)
    return base_weight * conf
