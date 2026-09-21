"""Wraps the Core's write API so the positioning-writer stage can persist the
generated value proposition/differentiation/messaging. generated_at_change_log_id
is deliberately not an LLM-facing parameter — it's the staleness anchor
(core/models.py's Positioning.generated_at_change_log_id), a Core read computed
before the pipeline ever ran, injected here the same way
recommendation_writer.py injects 'reach' without exposing it to the model.
"""

from google.adk.tools.tool_context import ToolContext

from open_aeo.core import service


def write_positioning(
    value_proposition: str,
    differentiation_points: list[dict],
    messaging_pillars: list[dict],
    tool_context: ToolContext,
    target_icp_id: int | None = None,
) -> dict:
    """Writes one Positioning & Messaging doc for this property.

    Args:
      value_proposition: a short, concrete statement of what this company offers
        and to whom.
      differentiation_points: list of {"point": str, "evidence": str} — each
        point must cite a specific piece of evidence from the loaded
        grounding_context (e.g. a named competitor's actual gap found by
        competitive_signal_agent). Do not include a point the evidence doesn't
        support.
      messaging_pillars: list of {"pillar": str, "description": str, "evidence":
        str} — each grounded in a specific ICP/persona pain point from
        grounding_context.
      target_icp_id: the id of the ICP segment (from grounding_context) this
        positioning is primarily aimed at, if the evidence supports picking one.
    """
    positioning_run_id = tool_context.state["positioning_run_id"]
    generated_at_change_log_id = tool_context.state["generated_at_change_log_id"]

    positioning_id = service.create_positioning(
        source_run_id=positioning_run_id,
        value_proposition=value_proposition,
        differentiation_points=differentiation_points,
        messaging_pillars=messaging_pillars,
        generated_at_change_log_id=generated_at_change_log_id,
        target_icp_id=target_icp_id,
    )
    return {"positioning_id": positioning_id, "status": "created"}
