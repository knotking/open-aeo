"""Wraps the Core's write API for the Voice-of-Customer synthesis stage. The
countable fields (mention_count, sentiment_breakdown, top_alternatives) come
straight from what load_reddit_history already computed and put in session state —
never from the LLM — so only recurring_themes (real narrative synthesis) is
LLM-authored.
"""

from google.adk.tools.tool_context import ToolContext

from open_aeo.core import service


def write_voc_summary(recurring_themes: list[str], tool_context: ToolContext) -> dict:
    """Writes one Voice-of-Customer summary for this property, merging your
    recurring_themes with the deterministic mention counts already computed by
    load_reddit_history.

    Args:
      recurring_themes: short, real-mention-grounded themes found across the Reddit
        history in session state — e.g. "frequently recommended as a free
        alternative to X", "praised for Y in troubleshooting threads". Do not
        invent a theme that isn't supported by at least one mention in the history.
    """
    research_run_id = tool_context.state["research_run_id"]
    history = tool_context.state["reddit_history"]

    summary_id = service.create_voc_summary(
        source_run_id=research_run_id,
        mention_count=history["mention_count"],
        sentiment_breakdown=history["sentiment_breakdown"],
        top_alternatives=history["top_alternatives"],
        recurring_themes=recurring_themes,
    )
    return {"voc_summary_id": summary_id, "status": "created"}
