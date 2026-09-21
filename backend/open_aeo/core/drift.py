"""Diffs two AuditRun dicts (service._audit_run_to_dict shape) to surface what
changed in an AI engine's answer about a property since its last scan.

Pure function, no I/O — the two most recent AuditRun rows for a property already
carry everything needed (category_scores, citation_findings), so this is a
computed view rather than a new persisted entity, mirroring core/overview.py's
own "build one response-shaped dict from data that already exists" pattern.
"""

CATEGORY_DRIFT_THRESHOLD = 5.0


def _category_deltas(previous: dict, current: dict) -> list[dict]:
    previous_by_id = {c["id"]: c for c in previous["category_scores"]}
    deltas = []
    for cat in current["category_scores"]:
        prev_cat = previous_by_id.get(cat["id"])
        if prev_cat is None:
            continue
        delta = round(cat["score"] - prev_cat["score"], 1)
        if abs(delta) < CATEGORY_DRIFT_THRESHOLD:
            continue
        deltas.append(
            {
                "category_id": cat["id"],
                "name": cat["name"],
                "previous_score": prev_cat["score"],
                "current_score": cat["score"],
                "delta": delta,
            }
        )
    return deltas


def _engine_results_by_question(citation_findings: list[dict]) -> dict[str, dict]:
    return {entry["question"]: entry["engines"] for entry in citation_findings}


def _citation_changes(previous: dict, current: dict) -> list[dict]:
    previous_by_question = _engine_results_by_question(previous["citation_findings"])
    current_by_question = _engine_results_by_question(current["citation_findings"])

    changes = []
    # Only questions present in both runs are comparable — question_discovery_agent
    # regenerates the question set each run, so a question missing from one side is
    # just a different sample, not a drift signal.
    for question, current_engines in current_by_question.items():
        previous_engines = previous_by_question.get(question)
        if previous_engines is None:
            continue
        for engine, current_result in current_engines.items():
            previous_result = previous_engines.get(engine)
            if previous_result is None:
                continue

            if previous_result["cited"] != current_result["cited"]:
                kind = "citation_gained" if current_result["cited"] else "citation_lost"
            elif previous_result["mentioned"] != current_result["mentioned"]:
                kind = "mention_gained" if current_result["mentioned"] else "mention_lost"
            else:
                continue

            changes.append(
                {
                    "question": question,
                    "engine": engine,
                    "kind": kind,
                    "previous": previous_result,
                    "current": current_result,
                }
            )
    return changes


def compute_drift(previous: dict, current: dict) -> dict:
    """previous/current are AuditRun dicts, newest of the pair passed as `current`.
    Returns {"category_deltas": [...], "citation_changes": [...]} — empty lists
    when nothing crosses the noise threshold or nothing is comparable."""
    return {
        "category_deltas": _category_deltas(previous, current),
        "citation_changes": _citation_changes(previous, current),
    }
