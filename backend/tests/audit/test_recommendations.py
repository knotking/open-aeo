from open_aeo.audit.engines.base import CheckResult
from open_aeo.audit.recommendations.generator import generate_recommendations
from open_aeo.audit.scoring.aggregator import score_category


def _check_def(**overrides):
    base = {
        "id": "test_check",
        "description": "Some check description",
        "severity": "high",
        "scoring_type": "binary",
        "check_weight_within_category": 1.0,
        "confidence_default": 1.0,
        "recommendation_template": {
            "root_cause": "root cause text",
            "business_impact": "business impact text",
            "how_to_fix": "how to fix text",
            "estimated_effort": "S",
        },
    }
    base.update(overrides)
    return base


def _category_def(checks, **overrides):
    base = {"id": "test_cat", "name": "Test Category", "weight": 10, "checks": checks}
    base.update(overrides)
    return base


class _FakeConfig:
    def __init__(self, categories):
        self.categories = categories


def test_generates_recommendation_for_failing_check():
    check = _check_def(id="a")
    category = _category_def([check])
    results = {"a": CheckResult(check_id="a", raw_value=False, evidence=None)}
    cat_score = score_category(category, results)

    recs = generate_recommendations(_FakeConfig([category]), results, {"test_cat": cat_score})

    assert len(recs) == 1
    rec = recs[0]
    assert rec.check_id == "a"
    assert rec.root_cause == "root cause text"
    assert rec.estimated_effort == "S"
    assert rec.expected_score_gain_check == 100.0
    assert rec.expected_ai_visibility_gain == "High"


def test_no_recommendation_for_passing_check():
    check = _check_def(id="a")
    category = _category_def([check])
    results = {"a": CheckResult(check_id="a", raw_value=True, evidence=None)}
    cat_score = score_category(category, results)

    recs = generate_recommendations(_FakeConfig([category]), results, {"test_cat": cat_score})
    assert recs == []


def test_no_recommendation_for_skipped_check():
    check = _check_def(id="a")
    category = _category_def([check])
    results = {"a": CheckResult.skip("a", "not implemented")}
    cat_score = score_category(category, results)

    recs = generate_recommendations(_FakeConfig([category]), results, {"test_cat": cat_score})
    assert recs == []


def test_no_recommendation_for_not_assessed_category():
    check = _check_def(id="a")
    category = _category_def([check])
    results = {"a": CheckResult.skip("a", "not implemented")}
    cat_score = score_category(category, results)
    assert cat_score.not_assessed is True

    recs = generate_recommendations(_FakeConfig([category]), results, {"test_cat": cat_score})
    assert recs == []


def test_recommendations_sorted_by_severity_then_impact():
    checks = [
        _check_def(id="low_sev", severity="low", check_weight_within_category=1.0),
        _check_def(id="critical_sev", severity="critical", check_weight_within_category=1.0),
        _check_def(id="high_sev", severity="high", check_weight_within_category=1.0),
    ]
    category = _category_def(checks)
    results = {
        "low_sev": CheckResult(check_id="low_sev", raw_value=False, evidence=None),
        "critical_sev": CheckResult(check_id="critical_sev", raw_value=False, evidence=None),
        "high_sev": CheckResult(check_id="high_sev", raw_value=False, evidence=None),
    }
    cat_score = score_category(category, results)

    recs = generate_recommendations(_FakeConfig([category]), results, {"test_cat": cat_score})
    assert [r.check_id for r in recs] == ["critical_sev", "high_sev", "low_sev"]


def test_bonus_check_recommendation_has_zero_category_gain():
    # A category with only a failing bonus check and no assessed regular checks would
    # be not_assessed (excluded entirely) — include a passing regular check so the
    # category itself is assessed, isolating what we're actually testing: that the
    # bonus check's own recommendation reports zero category-score impact.
    bonus_check = _check_def(id="bonus_check", bonus=True, bonus_points=5)
    regular_check = _check_def(id="regular_check")
    category = _category_def([bonus_check, regular_check])
    results = {
        "bonus_check": CheckResult(check_id="bonus_check", raw_value=False, evidence=None),
        "regular_check": CheckResult(check_id="regular_check", raw_value=True, evidence=None),
    }
    cat_score = score_category(category, results)
    assert cat_score.not_assessed is False

    recs = generate_recommendations(_FakeConfig([category]), results, {"test_cat": cat_score})
    bonus_rec = next(r for r in recs if r.check_id == "bonus_check")
    assert bonus_rec.expected_category_score_gain == 0.0
