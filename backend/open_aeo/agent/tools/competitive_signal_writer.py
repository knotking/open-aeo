"""Wraps the Core's write API so the competitive-signal stage can persist findings
research_competitor gathered. Deliberately separate from that tool: research
gathers evidence, this writes only the pieces the LLM judged the evidence actually
supports — never a signal for a piece that came back None/empty.
"""

from google.adk.tools.tool_context import ToolContext

from open_aeo.core import service


def write_competitive_signal(
    competitor_name: str,
    signal_type: str,
    summary: str,
    tool_context: ToolContext,
    source_url: str | None = None,
    evidence: dict | None = None,
) -> dict:
    """Writes one real, evidence-backed finding about a named competitor.

    Args:
      competitor_name: the competitor's name.
      signal_type: one of self_positioning (from the competitor's own homepage),
        comparison_presence (head-to-head content found via search), or
        citation_share (this property's own AuditFinding.competitor_mentioned
        history — already provided in session state as
        'competitor_mention_summary', not something you need to research again).
      summary: a short, evidence-grounded description of the finding.
      source_url: the URL this finding came from, if applicable.
      evidence: optional supporting data (e.g. the raw fetched fields).
    """
    research_run_id = tool_context.state["research_run_id"]
    signal_id = service.create_competitive_signal(
        source_run_id=research_run_id,
        competitor_name=competitor_name,
        signal_type=signal_type,
        summary=summary,
        source_url=source_url,
        evidence=evidence,
    )
    return {"competitive_signal_id": signal_id, "status": "created"}
