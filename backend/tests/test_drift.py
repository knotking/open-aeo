from open_aeo.core.drift import compute_drift


def _audit_run(category_scores=None, citation_findings=None):
    """Minimal AuditRun-dict fixture — compute_drift only reads these two keys."""
    return {
        "category_scores": category_scores or [],
        "citation_findings": citation_findings or [],
    }


def _engine_result(mentioned, cited, cited_urls=None):
    return {"mentioned": mentioned, "cited": cited, "cited_urls": cited_urls or []}


# --- category_deltas ---------------------------------------------------------


def test_category_delta_above_threshold_is_reported():
    previous = _audit_run(category_scores=[{"id": "crawlability", "name": "Crawlability", "score": 60.0, "weight": 10}])
    current = _audit_run(category_scores=[{"id": "crawlability", "name": "Crawlability", "score": 74.0, "weight": 10}])

    drift = compute_drift(previous, current)

    assert drift["category_deltas"] == [
        {
            "category_id": "crawlability",
            "name": "Crawlability",
            "previous_score": 60.0,
            "current_score": 74.0,
            "delta": 14.0,
        }
    ]


def test_category_delta_below_threshold_is_not_reported():
    previous = _audit_run(category_scores=[{"id": "crawlability", "name": "Crawlability", "score": 60.0, "weight": 10}])
    current = _audit_run(category_scores=[{"id": "crawlability", "name": "Crawlability", "score": 63.0, "weight": 10}])

    drift = compute_drift(previous, current)

    assert drift["category_deltas"] == []


def test_category_delta_negative_direction_is_reported():
    previous = _audit_run(category_scores=[{"id": "freshness", "name": "Freshness", "score": 80.0, "weight": 5}])
    current = _audit_run(category_scores=[{"id": "freshness", "name": "Freshness", "score": 60.0, "weight": 5}])

    drift = compute_drift(previous, current)

    assert drift["category_deltas"][0]["delta"] == -20.0


def test_category_present_in_only_one_run_is_skipped():
    previous = _audit_run(category_scores=[])
    current = _audit_run(category_scores=[{"id": "crawlability", "name": "Crawlability", "score": 90.0, "weight": 10}])

    drift = compute_drift(previous, current)

    assert drift["category_deltas"] == []


# --- citation_changes ---------------------------------------------------------


def test_citation_gained_is_reported():
    previous = _audit_run(
        citation_findings=[{"question": "best widget tool?", "engines": {"gemini": _engine_result(True, False)}}]
    )
    current = _audit_run(
        citation_findings=[{"question": "best widget tool?", "engines": {"gemini": _engine_result(True, True)}}]
    )

    drift = compute_drift(previous, current)

    assert len(drift["citation_changes"]) == 1
    change = drift["citation_changes"][0]
    assert change["kind"] == "citation_gained"
    assert change["question"] == "best widget tool?"
    assert change["engine"] == "gemini"


def test_citation_lost_is_reported():
    previous = _audit_run(
        citation_findings=[{"question": "best widget tool?", "engines": {"perplexity": _engine_result(True, True)}}]
    )
    current = _audit_run(
        citation_findings=[{"question": "best widget tool?", "engines": {"perplexity": _engine_result(True, False)}}]
    )

    drift = compute_drift(previous, current)

    assert drift["citation_changes"][0]["kind"] == "citation_lost"


def test_mention_gained_and_lost_are_reported():
    previous = _audit_run(
        citation_findings=[{"question": "q1", "engines": {"anthropic": _engine_result(False, False)}}]
    )
    current = _audit_run(
        citation_findings=[{"question": "q1", "engines": {"anthropic": _engine_result(True, False)}}]
    )
    assert compute_drift(previous, current)["citation_changes"][0]["kind"] == "mention_gained"

    # Reverse direction.
    assert compute_drift(current, previous)["citation_changes"][0]["kind"] == "mention_lost"


def test_citation_flip_takes_precedence_over_mention_flip():
    # cited flips False -> True while mentioned also flips True -> False — an
    # engine that stops mentioning by name but now cites/grounds on a page is a
    # citation signal, not a mention-lost signal.
    previous = _audit_run(citation_findings=[{"question": "q1", "engines": {"gemini": _engine_result(True, False)}}])
    current = _audit_run(citation_findings=[{"question": "q1", "engines": {"gemini": _engine_result(False, True)}}])

    drift = compute_drift(previous, current)

    assert drift["citation_changes"][0]["kind"] == "citation_gained"


def test_question_present_in_only_one_run_is_ignored():
    previous = _audit_run(citation_findings=[{"question": "old question", "engines": {"gemini": _engine_result(True, True)}}])
    current = _audit_run(citation_findings=[{"question": "new question", "engines": {"gemini": _engine_result(False, False)}}])

    drift = compute_drift(previous, current)

    assert drift["citation_changes"] == []


def test_engine_present_in_only_one_run_is_ignored():
    previous = _audit_run(citation_findings=[{"question": "q1", "engines": {"gemini": _engine_result(True, True)}}])
    current = _audit_run(
        citation_findings=[{"question": "q1", "engines": {"gemini": _engine_result(True, True), "anthropic": _engine_result(True, False)}}]
    )

    drift = compute_drift(previous, current)

    assert drift["citation_changes"] == []


def test_unchanged_result_produces_no_change():
    previous = _audit_run(citation_findings=[{"question": "q1", "engines": {"gemini": _engine_result(True, True)}}])
    current = _audit_run(citation_findings=[{"question": "q1", "engines": {"gemini": _engine_result(True, True)}}])

    drift = compute_drift(previous, current)

    assert drift["citation_changes"] == []


# --- empty-input edge cases ---------------------------------------------------


def test_compute_drift_with_empty_runs_returns_empty_lists():
    drift = compute_drift(_audit_run(), _audit_run())
    assert drift == {"category_deltas": [], "citation_changes": []}
