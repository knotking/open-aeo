"""Structured output schema for the Reddit query-planning stage.

The plan is generated purely from crawled site content (see technical_scan.py) — the
LLM infers what the business does, then writes queries that describe the problem space
without ever naming the domain or company, so the resulting searches surface organic
discussion rather than searches biased toward finding the brand.
"""

from pydantic import BaseModel, Field


class RedditQueryPlan(BaseModel):
    inferred_problem_space: str = Field(
        description="The problem or need this domain's product/service addresses, "
        "inferred from its crawled website content."
    )
    inferred_product_category: str = Field(
        description="The general product/service category this domain belongs to."
    )
    queries: list[str] = Field(
        description="Natural-language Reddit search queries describing the problem "
        "space, product category, or use cases. Must NOT mention the domain, company, "
        "or brand name."
    )
