from unittest.mock import patch

from tests.conftest import seed_default_property
from open_aeo.audit.engines.base import CheckResult
from open_aeo.audit.runner import run_audit_framework

# Only these two checks resolve; every other check in every other category is
# absent from execute_audit's return value and so scores as skipped/not_assessed —
# same mocking pattern as tests/test_api_audits.py's test_run_audit_returns_scored_result.
_FAKE_RESULTS = {
    "organization_schema": CheckResult(check_id="organization_schema", raw_value=1.0, evidence={}),  # structured_semantics -> 100
    "robots_txt_validity": CheckResult(check_id="robots_txt_validity", raw_value=False, evidence={}),  # crawlability -> 0
}


def test_run_audit_framework_without_overrides_uses_config_defaults():
    prop = seed_default_property()

    with patch("open_aeo.audit.orchestrator.executor.execute_audit", return_value=_FAKE_RESULTS):
        result = run_audit_framework("Acme", "acme.com", [], "quick", prop["team_id"], prop["id"])

    weights = {c.category_id: c.weight for c in result.categories if not c.not_assessed}
    assert weights == {"structured_semantics": 13, "crawlability": 10}
    # (100 * 13 + 0 * 10) / (13 + 10)
    assert result.overall_score == 1300 / 23


def test_run_audit_framework_applies_property_weight_overrides():
    prop = seed_default_property()
    overrides = {"crawlability": 90, "structured_semantics": 1}

    with patch("open_aeo.audit.orchestrator.executor.execute_audit", return_value=_FAKE_RESULTS):
        baseline = run_audit_framework("Acme", "acme.com", [], "quick", prop["team_id"], prop["id"])
        overridden = run_audit_framework(
            "Acme", "acme.com", [], "quick", prop["team_id"], prop["id"], weight_overrides=overrides
        )

    # crawlability (score 0) now dominates instead of structured_semantics (score 100).
    assert overridden.overall_score < baseline.overall_score
    assert overridden.overall_score == 100 / 91

    overridden_weights = {c.category_id: c.weight for c in overridden.categories if not c.not_assessed}
    assert overridden_weights == {"structured_semantics": 1, "crawlability": 90}


def test_run_audit_framework_empty_overrides_behaves_like_none():
    prop = seed_default_property()

    with patch("open_aeo.audit.orchestrator.executor.execute_audit", return_value=_FAKE_RESULTS):
        without = run_audit_framework("Acme", "acme.com", [], "quick", prop["team_id"], prop["id"])
        with_empty = run_audit_framework(
            "Acme", "acme.com", [], "quick", prop["team_id"], prop["id"], weight_overrides={}
        )

    assert without.overall_score == with_empty.overall_score
