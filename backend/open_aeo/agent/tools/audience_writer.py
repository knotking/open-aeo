"""Wraps the Core's write API so the target-audience stage can persist ICP segments
and, per segment, the personas within it.
"""

from google.adk.tools.tool_context import ToolContext

from open_aeo.core import service


def write_icp(
    segment_name: str,
    description: str,
    pain_points: list[str],
    tool_context: ToolContext,
    evidence: dict | None = None,
) -> dict:
    """Writes one ideal-customer-profile segment.

    Args:
      segment_name: short label for this segment (e.g. "Growth-stage B2B SaaS").
      description: firmographics and problem fit, in prose — who they are and why
        this product/category fits their situation.
      pain_points: the problems this segment has that the audited company's
        product/category addresses.
      evidence: optional supporting data (e.g. which crawled content signals or
        recommendation gaps this segment was inferred from).

    Returns the created ICP's id — pass it as icp_id to write_persona for every
    persona belonging to this segment.
    """
    research_run_id = tool_context.state["research_run_id"]
    icp_id = service.create_icp(
        source_run_id=research_run_id,
        segment_name=segment_name,
        description=description,
        pain_points=pain_points,
        evidence=evidence,
    )
    return {"icp_id": icp_id, "status": "created"}


def write_persona(
    icp_id: int,
    name: str,
    role_title: str,
    goals: list[str],
    pain_points: list[str],
    tool_context: ToolContext,
    evidence: dict | None = None,
) -> dict:
    """Writes one persona within an already-written ICP segment.

    Args:
      icp_id: the id returned by a prior write_icp call for this persona's segment.
      name: a short, descriptive label (e.g. "Growth-stage VP of Marketing").
      role_title: the persona's job title/role.
      goals: what this persona is trying to accomplish.
      pain_points: this persona's specific frustrations, distinct from the ICP
        segment's broader pain points.
      evidence: optional supporting data.
    """
    research_run_id = tool_context.state["research_run_id"]
    persona_id = service.create_persona(
        icp_id=icp_id,
        name=name,
        role_title=role_title,
        goals=goals,
        pain_points=pain_points,
        source_run_id=research_run_id,
        evidence=evidence,
    )
    return {"persona_id": persona_id, "status": "created"}
