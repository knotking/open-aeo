"""Verdict thresholds (§7) — applied uniformly at check, category, and overall level.
Deliberately separate from `severity` (a fixed property of a check, how much it
matters if it fails) — this is the numeric outcome of one specific run.
"""

THRESHOLDS = [
    (90.0, "pass_excellent"),
    (70.0, "pass_good"),
    (50.0, "warning"),
    (25.0, "fail"),
    (0.0, "critical"),
]


def verdict(score: float) -> str:
    for floor, label in THRESHOLDS:
        if score >= floor:
            return label
    return "critical"
