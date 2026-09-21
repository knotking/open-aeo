"""Turns a mode + the loaded config into an ordered execution plan.

Ordering here is by *engine*, not individual check — every implemented engine's
run_checks() computes all the checks it owns in one batch against already-fetched
data, so the real sequencing constraint is "crawler must run before anything that
reads SiteData" and "schema_parser before crawler's sameas_cross_verification",
matching the dependency graph and priority ordering in
docs/aeo-audit-framework.md §9/§10 at the granularity that's actually meaningful here.
"""

from dataclasses import dataclass

from open_aeo.audit.config_loader import AuditConfig

ENGINE_EXECUTION_ORDER = [
    "crawler",
    "schema_parser",
    "html_parser",
    "dom_parser",
    "heuristic",
    "llm_classifier",
    "llm_grounding_client",
    "reddit_client",
    "js_renderer",
    "entity_extractor",
    "knowledge_graph_client",
    "search_api",
    "github_api",
    "performance_analyzer",
    "embedding_similarity",
]


@dataclass(frozen=True)
class ExecutionPlan:
    mode_id: str
    mode: dict
    check_ids: set[str]
    engines_in_order: list[str]


def build_plan(config: AuditConfig, mode_id: str) -> ExecutionPlan:
    if mode_id not in config.modes:
        raise ValueError(f"unknown mode {mode_id!r}; known modes: {sorted(config.modes)}")

    mode = config.modes[mode_id]
    checks = config.checks_for_mode(mode_id)
    check_ids = {c["id"] for c in checks}
    engines_present = {c["engine"] for c in checks}

    engines_in_order = [e for e in ENGINE_EXECUTION_ORDER if e in engines_present]
    # Any engine not in the known list still gets included, appended at the end —
    # a forward-compat safety net so a newly-added engine in config never silently
    # gets dropped just because plan_builder.py wasn't updated for it.
    engines_in_order += sorted(engines_present - set(engines_in_order))

    return ExecutionPlan(mode_id=mode_id, mode=mode, check_ids=check_ids, engines_in_order=engines_in_order)
