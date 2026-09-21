"""Thin Jinja2 rendering wrappers around the plain dicts open_aeo.reporting.data
builds. Templates are self-contained (inline CSS, no external asset loading) so a
saved/emailed report renders identically outside the app — same reasoning as the
frontend's chart CSS keeping everything dependency-free.
"""

import datetime as dt
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

_env = Environment(
    loader=FileSystemLoader(Path(__file__).parent / "templates"),
    autoescape=select_autoescape(["html"]),
)


def _format_dt(value: dt.datetime | None) -> str:
    if value is None:
        return "—"
    return value.strftime("%Y-%m-%d %H:%M UTC")


def _format_evidence_value(value, max_items: int = 5, max_len: int = 80) -> str:
    if isinstance(value, (list, set, tuple)):
        items = list(value)
        shown = ", ".join(str(i) for i in items[:max_items])
        if len(items) > max_items:
            shown += f", +{len(items) - max_items} more"
        return shown
    if isinstance(value, dict):
        return "{" + ", ".join(f"{k}: {_format_evidence_value(v)}" for k, v in list(value.items())[:max_items]) + "}"
    s = str(value)
    return s if len(s) <= max_len else s[:max_len] + "…"


# The AEO Analyst report's own 0-100 verdict scale (agent/tools/aeo_analyst.py) —
# "Poor / Fair / Good / Excellent" per that report's own spec, distinct from
# audit/scoring/thresholds.py's 5-tier checklist bands (different score
# population) and reusing base.html's existing verdict-pass_excellent/pass_good/
# warning/fail classes rather than inventing new colors.
_ANALYST_VERDICT_BANDS = [
    (80, ("Excellent", "pass_excellent")),
    (60, ("Good", "pass_good")),
    (40, ("Fair", "warning")),
    (0, ("Poor", "fail")),
]


def _analyst_verdict(score: int | None) -> dict | None:
    if score is None:
        return None
    for floor, (label, css_class) in _ANALYST_VERDICT_BANDS:
        if score >= floor:
            return {"label": label, "css_class": css_class}
    return {"label": "Poor", "css_class": "fail"}


def _format_evidence(value) -> str:
    """Every check's raw evidence dict, condensed to one readable line — the "why"
    behind a score, not just the number. Evidence shapes vary per check (a URL/status
    pair, matched domains, claims checked, ...) so this stays generic rather than
    special-casing each engine's evidence schema."""
    if value is None or value == {}:
        return ""
    if isinstance(value, dict):
        return "; ".join(f"{k}: {_format_evidence_value(v)}" for k, v in value.items())
    return _format_evidence_value(value)


_env.filters["dt"] = _format_dt
_env.filters["evidence"] = _format_evidence
_env.filters["analyst_verdict"] = _analyst_verdict


def render_agent_run(data: dict) -> str:
    return _env.get_template("agent_run.html").render(**data)


def render_audit_run(data: dict) -> str:
    return _env.get_template("audit_run.html").render(**data)


def render_property(data: dict) -> str:
    return _env.get_template("property.html").render(**data)
