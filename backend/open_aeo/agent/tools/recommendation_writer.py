"""Wraps the Core's write API so the recommendation-writer LLM stage can turn scored
gaps into persisted, prioritized backlog items.
"""

from google.adk.tools.tool_context import ToolContext

from open_aeo.core import service


def write_recommendation(
    surface: str,
    signal_type: str,
    title: str,
    description: str,
    rationale: str,
    priority: str,
    estimated_effort: str,
    tool_context: ToolContext,
    evidence: dict | None = None,
) -> dict:
    """Writes one prioritized recommendation to the Core's backlog.

    Args:
      surface: one of content, technical_seo, structured_data, entity_optimization.
      signal_type: one of discoverability, citation_rate, authority.
      title: short, human-readable recommendation title.
      description: what should be done.
      rationale: why — the evidence-backed reason this gap matters.
      priority: one of critical, high, medium, low.
      estimated_effort: one of S, M, L — a rough sizing of the work involved, not a
        time estimate (S: a single edit/config change; M: new content or a
        multi-step change; L: a structural change or new capability).
      evidence: optional supporting data (e.g. counts, example questions).
    """
    run_id = tool_context.state["run_id"]
    company_domain = tool_context.state["company_domain"]

    # Computed here, not left to the LLM: how many of this run's own buyer
    # questions the signal_type gap this recommendation addresses actually shows
    # up in — a same-run sample count, not a market-size estimate (see
    # service.summarize_signal_findings). Always injected, overriding any
    # "reach" key the model might otherwise have guessed at.
    evidence = dict(evidence) if evidence else {}
    evidence["reach"] = service.summarize_signal_findings(run_id, signal_type)

    rec_id = service.create_recommendation(
        run_id=run_id,
        company_domain=company_domain,
        surface=surface,
        signal_type=signal_type,
        title=title,
        description=description,
        rationale=rationale,
        priority=priority,
        estimated_effort=estimated_effort,
        evidence=evidence,
    )
    return {"recommendation_id": rec_id, "status": "created"}
