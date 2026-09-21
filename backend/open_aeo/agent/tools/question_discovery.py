"""Structured output schema for the question-discovery stage.

Generated purely from crawled site content (technical_findings, from
technical_scan.py, which now runs before this stage) — the LLM infers what the
business actually does, then writes buyer questions about that problem space or
product category without ever naming the company/domain/competitors. A question
that already names the company can't test whether it comes up on its own merits,
which is exactly what citation_check_agent needs to measure — same reasoning
reddit_queries.py already applies to its own query generation.

This is still the plan's flagged approximation for "what buyers actually ask" —
there's no real buyer-research data source in the MVP — but it's now grounded in
this specific company's actual content instead of pure LLM speculation from just a
name and domain string.
"""

from pydantic import BaseModel, Field


class BuyerQuestions(BaseModel):
    inferred_problem_space: str = Field(
        description="The problem or need this domain's product/service addresses, "
        "inferred from its crawled website content."
    )
    inferred_product_category: str = Field(
        description="The general product/service category this domain belongs to."
    )
    questions: list[str] = Field(
        description="Representative questions a prospective buyer would ask an AI "
        "assistant while researching this problem space or product category. Must "
        "NOT mention the company, domain, or any competitor name."
    )
