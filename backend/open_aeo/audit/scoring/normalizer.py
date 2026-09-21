"""Turns a check's raw_value into a 0-100 raw_score, per that check's declared
scoring_type (§7 of docs/aeo-audit-framework.md). Engines never compute scores
themselves — this is the one place scoring_type gets interpreted, so every check of a
given type is scored consistently regardless of which engine measured it.
"""

PENALTY_PER_ISSUE = 25.0
READABILITY_IDEAL_LOW = 30.0
READABILITY_IDEAL_HIGH = 70.0


def score_binary(raw_value) -> float:
    return 100.0 if raw_value else 0.0


def score_linear(raw_value) -> float:
    """raw_value is expected to be a 0.0-1.0 ratio, per how every `linear`-scored
    check's engine was built to report it."""
    return max(0.0, min(100.0, float(raw_value) * 100))


def score_penalty_curve(raw_value) -> float:
    """raw_value is an issue/error count; each issue costs PENALTY_PER_ISSUE points."""
    return max(0.0, 100.0 - float(raw_value) * PENALTY_PER_ISSUE)


def _score_readability(raw_value: float) -> float:
    """Flesch Reading Ease has a target band, not a monotonic 'higher is better'
    scale — score decays the further outside [30, 70] the value falls."""
    if READABILITY_IDEAL_LOW <= raw_value <= READABILITY_IDEAL_HIGH:
        return 100.0
    distance = (
        READABILITY_IDEAL_LOW - raw_value if raw_value < READABILITY_IDEAL_LOW else raw_value - READABILITY_IDEAL_HIGH
    )
    return max(0.0, 100.0 - distance * 2)


# Bucketed checks whose raw_value needs a specific interpretation beyond the generic
# fallback below. Add an entry here when a new bucketed check doesn't fit the
# bool/ratio/count default.
BUCKET_OVERRIDES = {"readability": _score_readability}


def score_bucketed(check_id: str, raw_value) -> float:
    if check_id in BUCKET_OVERRIDES:
        return BUCKET_OVERRIDES[check_id](raw_value)
    if isinstance(raw_value, bool):
        return score_binary(raw_value)
    if isinstance(raw_value, (int, float)):
        if 0.0 <= raw_value <= 1.0:
            return score_linear(raw_value)
        # A count-like value with no dedicated override: mild diminishing-returns
        # curve rather than a hard cliff, documented as a generic fallback.
        return max(0.0, min(100.0, raw_value * 25))
    return 0.0


def compute_raw_score(check_def: dict, raw_value) -> float:
    if raw_value is None:
        return 0.0
    scoring_type = check_def["scoring_type"]
    if scoring_type == "binary":
        return score_binary(raw_value)
    if scoring_type == "linear":
        return score_linear(raw_value)
    if scoring_type == "penalty_curve":
        return score_penalty_curve(raw_value)
    if scoring_type == "bucketed":
        return score_bucketed(check_def["id"], raw_value)
    raise ValueError(f"unknown scoring_type {scoring_type!r} for check {check_def['id']!r}")
