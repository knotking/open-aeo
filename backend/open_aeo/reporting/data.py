"""Builds plain report dicts — pure data, no HTML/formatting. Consumed by html.py's
Jinja renderers, and returned directly (as JSON) for the ?format=json report path, so
these functions are the single source of truth for what a report contains.

`property_ids=None` on the run-level builders skips the visibility check, matching
open_aeo.core.service's convention for trusted internal callers — used when
build_property_report has already confirmed the property itself is visible and just
needs its latest runs, which are visible by construction (they belong to that
property).
"""

import datetime as dt

from open_aeo.core import service

_METRIC_LABELS = {
    "discoverability": "Discoverability",
    "citation_rate": "Citation share",
    "authority": "Authority",
}


def _narrative_summary(summary: dict, company_name: str) -> str | None:
    """A deterministic (no LLM, same "pure aggregation" property as compute_scores
    itself) plain-English restatement of the headline metrics — states
    discoverability with its raw count, leaderboard rank and sentiment when
    available, and calls out the strongest/weakest of discoverability/
    citation_rate/authority. Exists so the Metrics section reads as a sentence a
    reader can act on rather than a wall of unconnected percentages. Returns None
    when there's nothing to say yet (no findings scored), and also for runs
    computed before discoverability_count/citation_count/authority_count existed
    (older stored summaries) rather than fabricating a misleading "0 of 0" next to
    a real, nonzero percentage — the same "don't guess" reasoning as
    sentiment/leaderboard's own graceful degrade on old data."""
    total = summary.get("total_findings") or 0
    if not total:
        return None
    if not all(k in summary for k in ("discoverability_total", "citation_total", "authority_total")):
        return None

    metrics = {
        "discoverability": (
            summary.get("discoverability", 0.0),
            summary.get("discoverability_count", 0),
            summary.get("discoverability_total", 0),
        ),
        "citation_rate": (
            summary.get("citation_rate", 0.0),
            summary.get("citation_count", 0),
            summary.get("citation_total", 0),
        ),
        "authority": (
            summary.get("authority", 0.0),
            summary.get("authority_count", 0),
            summary.get("authority_total", 0),
        ),
    }
    disc_pct, disc_count, disc_total = metrics["discoverability"]
    sentences = [f"{company_name} was mentioned in {disc_count} of {disc_total} tested responses ({disc_pct * 100:.0f}%)."]

    leaderboard = summary.get("visibility_leaderboard") or []
    if len(leaderboard) > 1:
        rank = next((i + 1 for i, row in enumerate(leaderboard) if row.get("is_brand")), None)
        if rank is not None:
            sentences.append(f"That ranks {company_name} #{rank} of {len(leaderboard)} tracked brands by visibility.")

    sentiment = summary.get("brand_sentiment") or {}
    if sentiment.get("classified_count"):
        sentences.append(
            f"Sentiment reads positive in {sentiment['positive_count']} of {sentiment['classified_count']} brand mentions."
        )

    # Only compare metrics that actually had a denominator — citation_rate/authority
    # can be 0/0 (e.g. an anthropic-only run has no grounded-capable engine, so
    # citation_total is 0), which isn't "weak," it's "not measured."
    scored = {k: v for k, v in metrics.items() if v[2] > 0}
    if len(scored) > 1:
        weakest_key = min(scored, key=lambda k: scored[k][0])
        strongest_key = max(scored, key=lambda k: scored[k][0])
        if weakest_key != strongest_key:
            s_pct, s_count, s_total = scored[strongest_key]
            w_pct, w_count, w_total = scored[weakest_key]
            sentences.append(
                f"{_METRIC_LABELS[strongest_key]} is the strongest signal at {s_pct * 100:.0f}% "
                f"({s_count} of {s_total}); {_METRIC_LABELS[weakest_key]} has the most room to improve "
                f"at {w_pct * 100:.0f}% ({w_count} of {w_total})."
            )

    return " ".join(sentences)


def _rank_of_brand(leaderboard: list[dict]) -> int | None:
    return next((i + 1 for i, row in enumerate(leaderboard) if row.get("is_brand")), None)


def _pct_point_delta(current: float, previous: float) -> float:
    return round((current - previous) * 100, 1)


def _previous_completed_run(run: dict) -> dict | None:
    """The most recent completed run for the same property, strictly before this
    one — used to show "vs previous scan" deltas. Looked up by property here (not
    passed in) since callers of build_agent_run_report only have a run_id, not the
    run's sibling history. list_agent_runs is already ordered newest-first (see
    core/service.py); the started_at check (not just "skip this run's own id") is
    what makes this correct when viewing an *older* run's report too — without it,
    a newer sibling would be picked as "previous," showing a delta against the
    future."""
    siblings = service.list_agent_runs([run["property_id"]])
    for sibling in siblings:
        if (
            sibling["id"] != run["id"]
            and sibling["status"] == "completed"
            and sibling["summary"]
            and sibling["started_at"] < run["started_at"]
        ):
            return sibling
    return None


def _compute_deltas(summary: dict, previous_run: dict) -> dict:
    previous_summary = previous_run["summary"]
    cur_sentiment = summary.get("brand_sentiment") or {}
    prev_sentiment = previous_summary.get("brand_sentiment") or {}
    return {
        "previous_run_id": previous_run["id"],
        "previous_started_at": previous_run["started_at"],
        "discoverability": _pct_point_delta(summary.get("discoverability", 0), previous_summary.get("discoverability", 0)),
        "citation_rate": _pct_point_delta(summary.get("citation_rate", 0), previous_summary.get("citation_rate", 0)),
        "authority": _pct_point_delta(summary.get("authority", 0), previous_summary.get("authority", 0)),
        "positive_sentiment": (
            _pct_point_delta(cur_sentiment.get("positive_pct", 0), prev_sentiment.get("positive_pct", 0))
            if cur_sentiment.get("classified_count") and prev_sentiment.get("classified_count")
            else None
        ),
        "rank": _rank_of_brand(summary.get("visibility_leaderboard") or []),
        "previous_rank": _rank_of_brand(previous_summary.get("visibility_leaderboard") or []),
    }


def _group_checks_by_category(check_results: list[dict], category_scores: list[dict]) -> list[dict]:
    """check_results/recommendations are stored flat (see AuditRun in core/models.py);
    the config is the source of truth for which category each check belongs to — the
    same thing the live orchestrator/scoring code keys off, so this regroup can never
    drift from what the config actually declares."""
    from open_aeo.audit.config_loader import load_audit_config

    cfg = load_audit_config()
    check_to_category: dict[str, str] = {}
    for category_def in cfg.categories:
        for check_def in category_def["checks"]:
            check_to_category[check_def["id"]] = category_def["id"]

    checks_by_category: dict[str, list[dict]] = {}
    for check in check_results:
        category_id = check_to_category.get(check["check_id"], "unknown")
        checks_by_category.setdefault(category_id, []).append(check)

    return [
        {**category_summary, "checks": checks_by_category.get(category_summary["id"], [])}
        for category_summary in category_scores
    ]


def audit_run_dict_to_result(audit_run: dict) -> dict:
    """Reshapes a stored AuditRun dict (flat check_results/recommendations, a
    category_scores summary list) into the nested category->checks shape
    open_aeo.audit.schemas.AuditResultOut expects — the same shape the live
    POST /api/audits response already has. Used by GET /api/runs/{id} so its nested
    `audit_run` field can be rendered with the existing AuditCategoryCard/
    AuditRecommendationCard frontend components unchanged."""
    categories = _group_checks_by_category(audit_run["check_results"], audit_run["category_scores"])
    return {
        "run_id": audit_run["id"],
        "company_name": audit_run["company_name"],
        "company_domain": audit_run["company_domain"],
        "mode": audit_run["mode"],
        "overall_score": audit_run["overall_score"],
        "overall_verdict": audit_run["overall_verdict"],
        "categories": [
            {
                "category_id": c["id"],
                "category_name": c["name"],
                "weight": c["weight"],
                "score": c["score"],
                "verdict": c["verdict"],
                "not_assessed": c["verdict"] == "not_assessed",
                "check_results": c["checks"],
            }
            for c in categories
        ],
        "recommendations": audit_run["recommendations"],
    }


def build_agent_run_report(run_id: int, property_ids: list[int] | None) -> dict | None:
    run = service.get_agent_run(run_id, property_ids)
    if run is None:
        return None

    findings_by_engine: dict[str, dict[str, int]] = {}
    # One row per distinct question tested, each carrying every engine's
    # mentioned/cited result for it — lets a reader see not just the aggregate rate
    # but which actual questions were asked and how each engine answered them.
    citation_findings: dict[str, dict] = {}
    for finding in run["findings"]:
        stats = findings_by_engine.setdefault(finding["engine"], {"mentioned": 0, "cited": 0, "total": 0})
        stats["total"] += 1
        if finding["brand_mentioned"]:
            stats["mentioned"] += 1
        if finding["brand_cited"]:
            stats["cited"] += 1

        question = finding["question"]
        entry = citation_findings.setdefault(question, {"question": question, "engines": {}})
        entry["engines"][finding["engine"]] = {
            "mentioned": finding["brand_mentioned"],
            "cited": finding["brand_cited"],
            "cited_urls": finding.get("cited_urls", []),
            "competitor_mentioned": finding.get("competitor_mentioned", []),
            "sentiment": finding.get("sentiment"),
            "sentiment_rationale": finding.get("sentiment_rationale"),
        }

    # The Audit Framework run triggered as this run's synthetic final stage (see
    # open_aeo/agent/run.py) — folded in here so one report covers both instead of
    # needing two separate ones.
    audit_run = run.get("audit_run")
    audit_section = None
    if audit_run is not None:
        audit_section = {
            "run_id": audit_run["id"],
            "mode": audit_run["mode"],
            "overall_score": audit_run["overall_score"],
            "overall_verdict": audit_run["overall_verdict"],
            "categories": _group_checks_by_category(audit_run["check_results"], audit_run["category_scores"]),
            "recommendations": audit_run["recommendations"],
            "visited_urls": audit_run["visited_urls"],
            "citation_findings": audit_run["citation_findings"],
        }

    summary = run["summary"] or {}
    narrative_summary = _narrative_summary(summary, run["company_name"]) if summary else None
    previous_run = _previous_completed_run(run) if summary else None
    deltas = _compute_deltas(summary, previous_run) if previous_run is not None else None

    return {
        "kind": "aeo_run",
        "run_id": run["id"],
        "company_name": run["company_name"],
        "company_domain": run["company_domain"],
        "competitors": run["competitors"],
        "status": run["status"],
        "summary": summary,
        "narrative_summary": narrative_summary,
        "deltas": deltas,
        "analyst_report": run["analyst_report"],
        "findings_by_engine": findings_by_engine,
        "citation_findings": list(citation_findings.values()),
        "reddit_mentions": run["reddit_mentions"],
        "recommendations": run["recommendations"],
        "started_at": run["started_at"],
        "completed_at": run["completed_at"],
        "visited_urls": run["visited_urls"],
        "engines": run["engines"],
        "audit": audit_section,
        "generated_at": dt.datetime.now(dt.timezone.utc),
    }


def build_audit_run_report(run_id: int, property_ids: list[int] | None) -> dict | None:
    run = service.get_audit_run(run_id, property_ids)
    if run is None:
        return None

    return {
        "kind": "audit_run",
        "run_id": run["id"],
        "company_name": run["company_name"],
        "company_domain": run["company_domain"],
        "competitors": run["competitors"],
        "mode": run["mode"],
        "overall_score": run["overall_score"],
        "overall_verdict": run["overall_verdict"],
        "categories": _group_checks_by_category(run["check_results"], run["category_scores"]),
        "recommendations": run["recommendations"],
        "visited_urls": run["visited_urls"],
        "citation_findings": run["citation_findings"],
        "created_at": run["created_at"],
        "generated_at": dt.datetime.now(dt.timezone.utc),
    }


_PROPERTY_BACKLOG_SIMPLE_CAP = 10


def simplify_report(data: dict) -> dict:
    """Trims a report dict down to its "simple" level — the same headline
    numbers + ranked recommendations a reader would see under the "Metrics" and
    "Highlights" sections of the HTML report, without the raw per-check/
    per-question evidence under "Detailed data". Used for both the `?level=
    simple` JSON response and (via the `level` value threaded into the Jinja
    context) to decide what the HTML template renders — this function is the
    one place "what simple drops" is defined, so the two output formats can't
    drift apart on it.
    """
    if data["kind"] == "aeo_run":
        simplified = {
            k: data[k]
            for k in (
                "kind", "run_id", "company_name", "company_domain", "competitors",
                "status", "summary", "narrative_summary", "deltas", "analyst_report",
                "recommendations", "started_at", "completed_at", "engines", "generated_at",
            )
        }
        if data["audit"] is not None:
            simplified["audit"] = {
                k: data["audit"][k] for k in ("run_id", "mode", "overall_score", "overall_verdict", "recommendations")
            }
        else:
            simplified["audit"] = None
        return simplified

    if data["kind"] == "audit_run":
        return {
            k: data[k]
            for k in (
                "kind", "run_id", "company_name", "company_domain", "competitors",
                "mode", "overall_score", "overall_verdict", "recommendations",
                "created_at", "generated_at",
            )
        }

    if data["kind"] == "property":
        return {
            "kind": data["kind"],
            "property": data["property"],
            "latest_agent_run": simplify_report(data["latest_agent_run"]) if data["latest_agent_run"] else None,
            "latest_audit_run": simplify_report(data["latest_audit_run"]) if data["latest_audit_run"] else None,
            "backlog": data["backlog"][:_PROPERTY_BACKLOG_SIMPLE_CAP],
            "generated_at": data["generated_at"],
        }

    raise ValueError(f"unknown report kind: {data['kind']!r}")


def build_property_report(public_id: str, user_id: int) -> dict | None:
    prop = service.get_property(public_id, user_id)
    if prop is None:
        return None

    timeline = service.get_property_timeline(public_id) or []  # newest-first
    latest_agent_entry = next((e for e in timeline if e["kind"] == "aeo_run"), None)

    visible = [prop["id"]]
    latest_agent_run = build_agent_run_report(latest_agent_entry["id"], visible) if latest_agent_entry else None

    # The latest audit result is either linked from the latest AEO run (the normal
    # path now that triggering the AEO agent also runs the checklist) or, for a
    # standalone audit-only run (the low-level POST /api/audits path), its own
    # timeline entry — walk newest-first and take whichever comes first.
    latest_audit_run = None
    for entry in timeline:
        if entry["kind"] == "audit_run":
            latest_audit_run = build_audit_run_report(entry["id"], visible)
            break
        if entry["kind"] == "aeo_run" and entry.get("audit_run_id"):
            latest_audit_run = build_audit_run_report(entry["audit_run_id"], visible)
            break

    return {
        "kind": "property",
        "property": prop,
        "latest_agent_run": latest_agent_run,
        "latest_audit_run": latest_audit_run,
        "backlog": service.list_recommendations(visible),
        "generated_at": dt.datetime.now(dt.timezone.utc),
    }
