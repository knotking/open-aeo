from open_aeo.audit.config_loader import AuditConfig, apply_category_weight_overrides


def _fake_config():
    return AuditConfig(
        categories=[
            {"id": "crawlability", "name": "Crawlability", "weight": 10, "checks": []},
            {"id": "structured_semantics", "name": "Structured Semantics", "weight": 13, "checks": []},
        ],
        modes={"quick": {"id": "quick"}},
        checks_by_id={},
        category_by_check_id={},
    )


def test_apply_category_weight_overrides_replaces_matching_categories():
    cfg = _fake_config()
    result = apply_category_weight_overrides(cfg, {"crawlability": 90})

    weights = {c["id"]: c["weight"] for c in result.categories}
    assert weights["crawlability"] == 90
    assert weights["structured_semantics"] == 13  # untouched


def test_apply_category_weight_overrides_preserves_modes_and_checks_unchanged():
    cfg = _fake_config()
    result = apply_category_weight_overrides(cfg, {"crawlability": 90})

    assert result.modes is cfg.modes
    assert result.checks_by_id is cfg.checks_by_id
    assert result.category_by_check_id is cfg.category_by_check_id


def test_apply_category_weight_overrides_empty_overrides_is_a_noop():
    cfg = _fake_config()
    result = apply_category_weight_overrides(cfg, {})

    assert [c["weight"] for c in result.categories] == [c["weight"] for c in cfg.categories]


def test_apply_category_weight_overrides_ignores_unknown_ids():
    # Unknown ids are rejected at the API boundary (open_aeo/api/properties.py), not
    # here — this function just doesn't apply what it doesn't recognize.
    cfg = _fake_config()
    result = apply_category_weight_overrides(cfg, {"not_a_real_category": 50})

    assert [c["weight"] for c in result.categories] == [c["weight"] for c in cfg.categories]


def test_apply_category_weight_overrides_does_not_mutate_original():
    cfg = _fake_config()
    apply_category_weight_overrides(cfg, {"crawlability": 90})

    assert cfg.categories[0]["weight"] == 10
