"""Wraps the Core's write API so the Reddit mention-analysis stage can persist organic
mentions it identifies.
"""

from google.adk.tools.tool_context import ToolContext

from open_aeo.core import service


def record_reddit_mention(
    subreddit: str,
    permalink: str,
    post_title: str,
    context_quote: str,
    sentiment: str,
    mention_trigger: str,
    tool_context: ToolContext,
    competing_alternatives: list[str] | None = None,
    search_query: str | None = None,
) -> dict:
    """Records one organic mention of the target domain found on Reddit.

    Only call this for a genuine, found mention — not for discussions where the
    company is absent.

    Args:
      subreddit: the subreddit the mention was found in (e.g. "r/webdev").
      permalink: full URL to the Reddit post the mention appeared in.
      post_title: the title of that post.
      context_quote: a short quote or paraphrase of the surrounding text showing how
        the company was mentioned.
      sentiment: one of positive, neutral, negative.
      mention_trigger: what kind of question or ask led to this mention (e.g. "user
        asking for free alternatives", "comparison thread", "troubleshooting question").
      competing_alternatives: other products/services mentioned in the same discussion.
      search_query: which generated query surfaced this discussion.
    """
    run_id = tool_context.state["run_id"]
    mention_id = service.record_reddit_mention(
        run_id=run_id,
        subreddit=subreddit,
        permalink=permalink,
        post_title=post_title,
        context_quote=context_quote,
        sentiment=sentiment,
        mention_trigger=mention_trigger,
        competing_alternatives=competing_alternatives or [],
        search_query=search_query,
    )
    return {"reddit_mention_id": mention_id, "status": "recorded"}
