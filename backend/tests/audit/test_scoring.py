import pytest

from open_aeo.audit.engines.base import CheckResult
from open_aeo.audit.scoring.aggregator import score_audit, score_category
from open_aeo.audit.scoring.normalizer import compute_raw_score
from open_aeo.audit.scoring.penalty_bonus import bonus_earned, gate_triggered
from open_aeo.audit.scoring.thresholds import verdict
from open_aeo.audit.scoring.weighting import effective_weight


def _check_def(**overrides):
    base = {
        "id": "test_check",
        "scoring_type": "binary",
        "check_weight_within_category": 0.5,
        "confidence_default": 0.9,
    }
    base.update(overrides)
    return base


# --- normalizer ------------------------------------------------------------------


def test_score_binary():
    assert compute_raw_score(_check_def(scoring_type="binary"), True) == 100.0
    assert compute_raw_score(_check_def(scoring_type="binary"), False) == 0.0


def test_score_linear():
    assert compute_raw_score(_check_def(scoring_type="linear"), 0.75) == 75.0
    assert compute_raw_score(_check_def(scoring_type="linear"), 0.0) == 0.0
    assert compute_raw_score(_check_def(scoring_type="linear"), 1.0) == 100.0


def test_score_penalty_curve():
    assert compute_raw_score(_check_def(scoring_type="penalty_curve"), 0) == 100.0
    assert compute_raw_score(_check_def(scoring_type="penalty_curve"), 2) == 50.0
    assert compute_raw_score(_check_def(scoring_type="penalty_curve"), 10) == 0.0  # clamped, not negative


def test_score_bucketed_readability_ideal_band():
    check = _check_def(id="readability", scoring_type="bucketed")
    assert compute_raw_score(check, 50) == 100.0  # within [30, 70]
    assert compute_raw_score(check, 30) == 100.0
    assert compute_raw_score(check, 70) == 100.0
    assert compute_raw_score(check, 20) < 100.0
    assert compute_raw_score(check, 90) < 100.0


def test_score_bucketed_generic_bool_and_ratio():
    check = _check_def(id="something_else", scoring_type="bucketed")
    assert compute_raw_score(check, True) == 100.0
    assert compute_raw_score(check, 0.4) == 40.0


def test_score_none_raw_value_is_zero():
    assert compute_raw_score(_check_def(scoring_type="binary"), None) == 0.0


# --- weighting -------------------------------------------------------------------


def test_effective_weight_uses_result_confidence_over_default():
    check = _check_def(check_weight_within_category=0.5, confidence_default=0.9)
    assert effective_weight(check, confidence=0.5) == 0.25
    assert effective_weight(check, confidence=None) == pytest.approx(0.45)


# --- thresholds ------------------------------------------------------------------


def test_verdict_boundaries():
    assert verdict(100) == "pass_excellent"
    assert verdict(90) == "pass_excellent"
    assert verdict(89.9) == "pass_good"
    assert verdict(70) == "pass_good"
    assert verdict(69.9) == "warning"
    assert verdict(50) == "warning"
    assert verdict(49.9) == "fail"
    assert verdict(25) == "fail"
    assert verdict(24.9) == "critical"
    assert verdict(0) == "critical"


# --- penalty_bonus -----------------------------------------------------------


def test_gate_triggered():
    gated_check = _check_def(critical_gate=True, gate_floor=20)
    assert gate_triggered(gated_check, 10) is True
    assert gate_triggered(gated_check, 30) is False
    assert gate_triggered(_check_def(critical_gate=False), 0) is False


def test_bonus_earned_only_when_achieved():
    bonus_check = _check_def(bonus=True, bonus_points=5)
    assert bonus_earned(bonus_check, 80) == 5
    assert bonus_earned(bonus_check, 10) == 0
    assert bonus_earned(_check_def(bonus=False), 100) == 0


# --- aggregator: score_category -----------------------------------------------


def _category_def(checks):
    return {"id": "test_cat", "name": "Test Category", "weight": 10, "checks": checks}


def test_score_category_weighted_average():
    category = _category_def(
        [
            _check_def(id="a", scoring_type="binary", check_weight_within_category=1.0, confidence_default=1.0),
            _check_def(id="b", scoring_type="binary", check_weight_within_category=1.0, confidence_default=1.0),
        ]
    )
    results = {
        "a": CheckResult(check_id="a", raw_value=True, evidence=None),
        "b": CheckResult(check_id="b", raw_value=False, evidence=None),
    }
    cs = score_category(category, results)
    assert cs.score == 50.0
    assert cs.verdict == "warning"
    assert cs.not_assessed is False


def test_score_category_excludes_skipped_checks():
    category = _category_def(
        [
            _check_def(id="a", scoring_type="binary", check_weight_within_category=1.0, confidence_default=1.0),
            _check_def(id="b", scoring_type="binary", check_weight_within_category=1.0, confidence_default=1.0),
        ]
    )
    results = {
        "a": CheckResult(check_id="a", raw_value=True, evidence=None),
        "b": CheckResult.skip("b", "not implemented"),
    }
    cs = score_category(category, results)
    assert cs.score == 100.0  # only "a" counted, not diluted by the skip
    assert cs.skipped_checks == ["b"]


def test_score_category_not_assessed_when_all_skipped():
    category = _category_def([_check_def(id="a", scoring_type="binary")])
    results = {"a": CheckResult.skip("a", "engine not implemented")}
    cs = score_category(category, results)
    assert cs.not_assessed is True
    assert cs.verdict == "not_assessed"


def test_score_category_critical_gate_caps_score():
    category = _category_def(
        [
            _check_def(
                id="gate", scoring_type="binary", critical_gate=True, gate_floor=20, gate_cap=40,
                check_weight_within_category=1.0, confidence_default=1.0,
            ),
            _check_def(id="other", scoring_type="binary", check_weight_within_category=1.0, confidence_default=1.0),
        ]
    )
    results = {
        "gate": CheckResult(check_id="gate", raw_value=False, evidence=None),  # fails, score 0 < floor 20
        "other": CheckResult(check_id="other", raw_value=True, evidence=None),  # would otherwise average to 50
    }
    cs = score_category(category, results)
    assert cs.gated is True
    assert cs.score <= 40.0


def test_score_category_bonus_adds_points_without_diluting_average():
    category = _category_def(
        [
            _check_def(id="core", scoring_type="binary", check_weight_within_category=1.0, confidence_default=1.0),
            _check_def(id="extra", scoring_type="binary", bonus=True, bonus_points=5),
        ]
    )
    results = {
        "core": CheckResult(check_id="core", raw_value=True, evidence=None),
        "extra": CheckResult(check_id="extra", raw_value=True, evidence=None),
    }
    cs = score_category(category, results)
    assert cs.score == 100.0  # 100 (core) + 5 bonus, clamped to 100
    assert cs.bonus_applied == 5


# --- aggregator: score_audit ---------------------------------------------------


def test_score_audit_combines_categories_and_excludes_not_assessed():
    config = type(
        "FakeConfig",
        (),
        {
            "categories": [
                _category_def([_check_def(id="a", scoring_type="binary", check_weight_within_category=1.0, confidence_default=1.0)])
                | {"id": "cat_a", "weight": 60},
                _category_def([_check_def(id="b", scoring_type="binary")]) | {"id": "cat_b", "weight": 40},
            ]
        },
    )()
    results = {
        "a": CheckResult(check_id="a", raw_value=True, evidence=None),  # cat_a scores 100
        "b": CheckResult.skip("b", "not implemented"),  # cat_b fully unassessed
    }
    audit_score = score_audit(config, results)
    assert "cat_b" in audit_score.not_assessed_categories
    # Only cat_a (weight 60) is assessed, so it alone determines the overall score.
    assert audit_score.overall_score == 100.0
    assert audit_score.overall_verdict == "pass_excellent"
