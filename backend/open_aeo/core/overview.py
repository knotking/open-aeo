"""Composes several Core reads into the single dict the property "overview"
dashboard needs — mirrors open_aeo/reporting/data.py's pattern of building one
response-shaped dict from data that already exists, rather than a new persisted
view. No schema changes: AuditRun.category_scores already carries everything the
trend/gauge need per run.
"""

import datetime as dt

from open_aeo.core import service
from open_aeo.core.drift import compute_drift


def _reshape_category_trend(audit_runs: list[dict]) -> dict[str, dict]:
    """audit_runs is newest-first (as service.list_audit_runs returns it); the trend
    arrays need oldest-first so a sparkline reads left-to-right chronologically."""
    trend: dict[str, dict] = {}
    for run in reversed(audit_runs):
        for cat in run["category_scores"]:
            entry = trend.setdefault(cat["id"], {"name": cat["name"], "weight": cat["weight"], "scores": []})
            entry["scores"].append(cat["score"])
    return trend


def _build_insight(category_trend: dict[str, dict]) -> dict | None:
    """Rule-based, not LLM-generated — deterministic and instant, consistent with the
    Audit Framework's own "formula over LLM judgment where possible" design. Picks the
    best- and worst-scoring categories by their latest measured score."""
    scored = [(cat_id, entry["name"], entry["scores"][-1]) for cat_id, entry in category_trend.items() if entry["scores"]]
    if not scored:
        return None

    best = max(scored, key=lambda s: s[2])
    worst = min(scored, key=lambda s: s[2])

    if best[0] == worst[0]:
        message = f"{best[1]} is the only category with real data so far — {best[2]:.0f}/100."
    else:
        message = f"Strong on {best[1]} ({best[2]:.0f}/100), but {worst[1]} needs work ({worst[2]:.0f}/100)."

    return {"message": message, "focus_category_id": worst[0], "focus_category_name": worst[1]}


def build_property_overview(public_id: str, user_id: int) -> dict | None:
    prop = service.get_property(public_id, user_id)
    if prop is None:
        return None

    visible = [prop["id"]]

    audit_runs = service.list_audit_runs(visible, limit=8)
    category_trend = _reshape_category_trend(audit_runs)
    latest_audit = audit_runs[0] if audit_runs else None

    pending = [r for r in service.list_recommendations(visible) if r["status"] == "pending"]
    needs_attention = {}
    for priority in ("critical", "high", "medium", "low"):
        bucket = [r for r in pending if r["priority"] == priority]
        needs_attention[priority] = {
            "count": len(bucket),
            "preview": [{"id": r["id"], "title": r["title"]} for r in bucket[:3]],
        }

    timeline = service.get_property_timeline(public_id) or []

    # audit_runs is newest-first — the two most recent are enough to diff, and
    # anything drifted over more than one run back is stale news by the time a
    # new run exists to compare against.
    drift = compute_drift(audit_runs[1], audit_runs[0]) if len(audit_runs) >= 2 else None

    return {
        "property": prop,
        "latest_audit": latest_audit,
        "category_trend": category_trend,
        "needs_attention": needs_attention,
        "recent_runs": timeline[:5],
        "insight": _build_insight(category_trend),
        "drift": drift,
        "generated_at": dt.datetime.now(dt.timezone.utc),
    }
