"""Reads this property's existing RedditMention history (already collected by the
AEO pipeline's reddit_mention_agent, not re-fetched here) and computes deterministic
counts — sentiment breakdown and top competing alternatives — so the LLM stage only
has to narrate recurring themes, not recompute anything countable. Same reasoning as
recommendation_writer.py's reach injection: what's countable shouldn't be
LLM-guessed.
"""

from collections import Counter

from google.adk.tools.tool_context import ToolContext

from open_aeo.core import service

TOP_ALTERNATIVES_LIMIT = 5


def load_reddit_history(tool_context: ToolContext) -> dict:
    """Loads and summarizes every RedditMention this property has accumulated
    across its AEO runs. Writes the result into session state as 'reddit_history'
    for write_voc_summary to read back; returns the same dict.
    """
    property_id = tool_context.state["property_id"]
    mentions = service.list_reddit_mentions_for_property(property_id)

    sentiment_counts = Counter(m["sentiment"] for m in mentions)
    alternative_counts: Counter = Counter()
    for mention in mentions:
        alternative_counts.update(mention["competing_alternatives"])

    history = {
        "mention_count": len(mentions),
        "sentiment_breakdown": {
            "positive": sentiment_counts.get("positive", 0),
            "neutral": sentiment_counts.get("neutral", 0),
            "negative": sentiment_counts.get("negative", 0),
        },
        "top_alternatives": [
            {"name": name, "count": count}
            for name, count in alternative_counts.most_common(TOP_ALTERNATIVES_LIMIT)
        ],
        "mentions": mentions,
    }
    tool_context.state["reddit_history"] = history
    return history
