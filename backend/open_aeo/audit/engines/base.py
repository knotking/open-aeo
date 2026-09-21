"""Shared result type every engine returns. Engines produce raw evidence only — never
a 0-100 score. Turning raw_value into a score by each check's declared `scoring_type`
is the scoring engine's job (open_aeo/audit/scoring/), not the engine's.
"""

from dataclasses import dataclass
from typing import Any


@dataclass
class CheckResult:
    check_id: str
    raw_value: Any
    evidence: Any
    confidence: float | None = None
    skipped: bool = False
    skip_reason: str | None = None

    @classmethod
    def skip(cls, check_id: str, reason: str) -> "CheckResult":
        return cls(check_id=check_id, raw_value=None, evidence=None, skipped=True, skip_reason=reason)
