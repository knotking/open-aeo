"""Critical-gate penalties and bonuses (§7). A gated check that fails below its floor
caps the whole category regardless of how well other checks scored — e.g. a blocked
robots.txt caps Crawlability even if every other crawlability check passes, because
nothing else in that category matters if the crawler can't get in. Bonus checks (e.g.
a genuine Wikipedia page) add flat points and are excluded from the weighted-average
denominator entirely — see aggregator.py.
"""


def gate_triggered(check_def: dict, raw_score: float) -> bool:
    return bool(check_def.get("critical_gate")) and raw_score < check_def.get("gate_floor", 20)


def gate_cap(check_def: dict) -> float:
    return check_def.get("gate_cap", 40)


def bonus_earned(check_def: dict, raw_score: float) -> float:
    """A bonus check only pays out once it's genuinely achieved, not partially."""
    if check_def.get("bonus") and raw_score >= 50.0:
        return check_def.get("bonus_points", 0)
    return 0.0
