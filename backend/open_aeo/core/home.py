"""Composes several Core reads across every property a user can see into the
single dict the cross-property "Home" landing dashboard needs — same
"compose existing reads into one response dict" pattern as open_aeo/core/overview.py,
just aggregated across properties instead of scoped to one.
"""

import datetime as dt

from open_aeo.audit.scoring.thresholds import verdict as score_verdict
from open_aeo.core import service

_VERDICT_BUCKETS = ["pass_excellent", "pass_good", "warning", "fail", "critical"]


def _latest_audit_by_property(audit_runs: list[dict]) -> dict[int, dict]:
    """audit_runs is newest-first (service.list_audit_runs's order); the first run
    seen per property_id is that property's latest."""
    latest: dict[int, dict] = {}
    for run in audit_runs:
        latest.setdefault(run["property_id"], run)
    return latest


def _build_home_insight(
    properties: list[dict],
    latest_by_property: dict[int, dict],
    critical_count: int,
    high_count: int,
) -> dict | None:
    """Rule-based, not LLM-generated — same "formula over LLM judgment where
    possible" design as the Audit Framework and the per-property insight."""
    if not properties:
        return None

    if not latest_by_property:
        noun = "property" if len(properties) == 1 else "properties"
        return {
            "message": f"No audits yet across {len(properties)} {noun} — trigger the AEO Agent on one to get started.",
            "focus_property_public_id": None,
            "focus_property_domain": None,
        }

    worst_prop_id, worst_run = min(latest_by_property.items(), key=lambda kv: kv[1]["overall_score"])
    worst_property = next(p for p in properties if p["id"] == worst_prop_id)

    if critical_count or high_count:
        total = critical_count + high_count
        urgency = f" — {critical_count} critical and {high_count} high-priority item{'s' if total != 1 else ''} open team-wide."
    else:
        urgency = " — no critical or high-priority items are open right now."

    message = f"{worst_property['company_domain']} needs the most attention ({worst_run['overall_score']:.0f}/100){urgency}"

    return {
        "message": message,
        "focus_property_public_id": worst_property["public_id"],
        "focus_property_domain": worst_property["company_domain"],
    }


def build_home_overview(user_id: int) -> dict:
    properties = service.list_properties_for_user(user_id)
    visible_ids = [p["id"] for p in properties]

    audit_runs = service.list_audit_runs(visible_ids, limit=200)
    latest_by_property = _latest_audit_by_property(audit_runs)

    distribution = {bucket: 0 for bucket in _VERDICT_BUCKETS}
    distribution["not_yet_audited"] = 0
    property_summaries = []
    scored: list[float] = []
    for prop in properties:
        latest = latest_by_property.get(prop["id"])
        if latest is None:
            distribution["not_yet_audited"] += 1
            latest_score, latest_verdict = None, None
        else:
            latest_score = latest["overall_score"]
            latest_verdict = score_verdict(latest_score)
            distribution[latest_verdict] += 1
            scored.append(latest_score)
        property_summaries.append(
            {
                "public_id": prop["public_id"],
                "company_name": prop["company_name"],
                "company_domain": prop["company_domain"],
                "access": prop["access"],
                "latest_score": latest_score,
                "latest_verdict": latest_verdict,
            }
        )

    average_score = sum(scored) / len(scored) if scored else None
    average_verdict = score_verdict(average_score) if average_score is not None else None

    public_id_by_property_id = {p["id"]: p["public_id"] for p in properties}

    pending = [r for r in service.list_recommendations(visible_ids) if r["status"] == "pending"]
    needs_attention = {}
    for priority in ("critical", "high", "medium", "low"):
        bucket = [r for r in pending if r["priority"] == priority]
        needs_attention[priority] = {
            "count": len(bucket),
            "preview": [
                {
                    "id": r["id"],
                    "title": r["title"],
                    "company_domain": r["company_domain"],
                    "property_public_id": public_id_by_property_id.get(r["property_id"]),
                }
                for r in bucket[:3]
            ],
        }

    activity: list[dict] = []
    for prop in properties:
        for entry in service.get_property_timeline(prop["public_id"]) or []:
            activity.append({**entry, "company_domain": prop["company_domain"], "property_public_id": prop["public_id"]})
    activity.sort(key=lambda e: e["timestamp"], reverse=True)

    insight = _build_home_insight(
        properties,
        latest_by_property,
        needs_attention["critical"]["count"],
        needs_attention["high"]["count"],
    )

    return {
        "property_count": len(properties),
        "average_score": average_score,
        "average_verdict": average_verdict,
        "verdict_distribution": distribution,
        "properties": property_summaries,
        "needs_attention": needs_attention,
        "recent_activity": activity[:8],
        "insight": insight,
        "generated_at": dt.datetime.now(dt.timezone.utc),
    }
