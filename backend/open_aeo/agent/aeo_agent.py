"""Assembles the AEO audit as an ADK SequentialAgent of eight stateless sub-agents.

Run-specific inputs (run_id, company_name, company_domain, competitors, question_count)
are passed in via session initial state (see agent/run.py) and read by tools through
ToolContext.state. Each LlmAgent's output_key writes into that same shared state, which
later stages reference via {state_key} templating in their instruction.
"""

from google.adk.agents import LlmAgent, SequentialAgent
from google.adk.models import Gemini

from open_aeo.agent.tools.audit_scoring import compute_scores
from open_aeo.agent.tools.citation_check import check_citations
from open_aeo.agent.tools.question_discovery import BuyerQuestions
from open_aeo.agent.tools.recommendation_writer import write_recommendation
from open_aeo.agent.tools.reddit_mention_writer import record_reddit_mention
from open_aeo.agent.tools.reddit_queries import RedditQueryPlan
from open_aeo.agent.tools.reddit_search import search_reddit
from open_aeo.agent.tools.technical_scan import scan_site
from open_aeo.gemini_client import GEMINI_RETRY_OPTIONS

# A single Gemini instance, reused across every sub-agent below, configured to
# ride out free-tier per-minute rate limits (see gemini_client.py) rather than
# failing a whole pipeline run on the first 429 — a run legitimately makes more
# than 5 Gemini calls in under a minute.
MODEL = Gemini(model="gemini-flash-latest", retry_options=GEMINI_RETRY_OPTIONS)

technical_scan_agent = LlmAgent(
    name="technical_scan_agent",
    model=MODEL,
    description="Scans the company's own domain for technical SEO and structured "
    "data signals.",
    instruction=(
        "Call the scan_site tool exactly once to check this company's domain for "
        "robots.txt, sitemap.xml, structured data (JSON-LD), and an llms.txt file. "
        "After calling the tool, briefly summarize what was found."
    ),
    tools=[scan_site],
    output_key="technical_scan_summary",
)

question_discovery_agent = LlmAgent(
    name="question_discovery_agent",
    model=MODEL,
    description="Generates representative buyer questions for the AEO audit.",
    instruction=(
        "Crawled site content for this domain is available below (from "
        "technical_findings): {technical_findings}\n\n"
        "First, infer what this business does — the problem it solves, its product "
        "category, and realistic use cases — based on that crawled content (page "
        "title, meta description, structured data, visible text excerpt) and, when "
        "present, the wikipedia_extract field (an independent third-party summary — "
        "weight it at least as heavily as the site's own self-description, since it "
        "isn't marketing copy).\n\n"
        "Then generate {question_count} realistic questions a prospective buyer would "
        "ask an AI assistant (like ChatGPT or Perplexity) while researching this "
        "problem space or product category — comparison, best-of-category, "
        "problem-first, and feature-specific phrasings. These must read like organic "
        "questions a real buyer would type — do NOT mention '{company_name}', "
        "'{company_domain}', or any competitor name in any question. The goal is to "
        "find out whether this company comes up on its own merits, not to ask about "
        "it directly — a question that already names the company can't test that."
    ),
    output_schema=BuyerQuestions,
    output_key="buyer_questions",
)

citation_check_agent = LlmAgent(
    name="citation_check_agent",
    model=MODEL,
    description="Queries enabled AI engines with the discovered buyer questions and "
    "records whether the company is mentioned or cited.",
    instruction=(
        "Call the check_citations tool exactly once to check citation/mention status "
        "for this company's buyer questions across the enabled engines. The questions "
        "are already available in session state as 'buyer_questions'. After calling "
        "the tool, briefly summarize how many findings were recorded."
    ),
    tools=[check_citations],
    output_key="citation_check_summary",
)

reddit_query_agent = LlmAgent(
    name="reddit_query_agent",
    model=MODEL,
    description="Infers what this domain's business does from crawled site content, "
    "then generates natural-language Reddit search queries describing that problem "
    "space and product category without naming the domain or company.",
    instruction=(
        "Crawled site content for this domain is available below (from "
        "technical_findings): {technical_findings}\n\n"
        "First, infer what this business does — the problem it solves, its product "
        "category, and realistic use cases — based on that crawled content (page "
        "title, meta description, structured data, visible text excerpt) and, when "
        "present, the wikipedia_extract field (an independent third-party summary).\n\n"
        "Then generate 4-6 natural-language Reddit search queries a real user would "
        "type when discussing this problem space, product category, or a relevant use "
        "case. These must read like organic Reddit searches — do NOT mention the "
        "domain, company, or brand name ('{company_name}' or '{company_domain}') in "
        "any query. The goal is to find organic mentions, not searches biased toward "
        "finding them."
    ),
    output_schema=RedditQueryPlan,
    output_key="reddit_query_plan",
)

reddit_search_agent = LlmAgent(
    name="reddit_search_agent",
    model=MODEL,
    description="Executes the generated Reddit search queries and collects the "
    "resulting discussions.",
    instruction=(
        "Call the search_reddit tool exactly once to run every query in the Reddit "
        "query plan. After calling the tool, briefly summarize how many discussions "
        "were found per query."
    ),
    tools=[search_reddit],
    output_key="reddit_search_summary",
)

reddit_mention_agent = LlmAgent(
    name="reddit_mention_agent",
    model=MODEL,
    description="Analyzes the collected Reddit discussions for organic mentions of "
    "this company, capturing where, context, sentiment, competing alternatives, and "
    "what kind of question or ask led to each mention.",
    instruction=(
        "The raw Reddit discussions collected for each query are below (from "
        "reddit_results): {reddit_results}\n\n"
        "This company is '{company_name}' (domain: {company_domain}). Read through "
        "every discussion — post titles and selftext — and determine which ones "
        "organically mention this company (by name, domain, or an unambiguous "
        "reference) versus discussions that don't mention it at all. Discussions "
        "without a mention still matter for your own understanding — they show what "
        "alternatives get recommended instead — but only call the tool for genuine, "
        "found mentions.\n\n"
        "For every real mention found, call record_reddit_mention once, capturing: "
        "the subreddit and permalink (where), a short quote or paraphrase of the "
        "surrounding text (context), the sentiment (positive/neutral/negative), any "
        "competing products/services mentioned in the same discussion, and what kind "
        "of question or ask led to the mention (e.g. 'user asking for free "
        "alternatives', 'comparison thread', 'troubleshooting question'). If no "
        "discussions mention the company at all, do not call the tool — say so "
        "plainly in your response instead."
    ),
    tools=[record_reddit_mention],
    output_key="reddit_mention_summary",
)

audit_scoring_agent = LlmAgent(
    name="audit_scoring_agent",
    model=MODEL,
    description="Aggregates raw findings into discoverability/citation_rate/authority "
    "scores.",
    instruction=(
        "Call the compute_scores tool exactly once to compute discoverability, "
        "citation_rate, and authority scores from the recorded audit findings. After "
        "calling the tool, briefly report the three scores."
    ),
    tools=[compute_scores],
    output_key="scoring_summary",
)

recommendation_writer_agent = LlmAgent(
    name="recommendation_writer_agent",
    model=MODEL,
    description="Turns scored gaps into a prioritized, actionable recommendation "
    "backlog.",
    instruction=(
        "You have several inputs in session state: audit_scores (the computed "
        "discoverability/citation_rate/authority scores), audit_findings (the raw "
        "per-question/per-engine findings, including which competitors were "
        "mentioned instead of this company), technical_findings (robots.txt / "
        "sitemap / structured data / llms.txt results for the company's domain), and "
        "reddit_mention_summary (whether this company came up organically in Reddit "
        "discussions about its problem space, and what alternatives got recommended "
        "when it didn't).\n\n"
        "audit_scores: {audit_scores}\n"
        "technical_findings: {technical_findings}\n"
        "reddit_mention_summary: {reddit_mention_summary}\n\n"
        "Identify the most impactful gaps and, for each one, call write_recommendation "
        "once. Each recommendation must map to exactly one surface: 'content' (a "
        "content gap — a question/topic with no citation, or an absence from organic "
        "Reddit discussion where competitors are being recommended instead), "
        "'technical_seo' (missing robots.txt/sitemap), 'structured_data' (missing or "
        "incomplete JSON-LD, e.g. no Organization or FAQPage schema), or "
        "'entity_optimization' (weak brand entity presence relative to competitors, "
        "including in community discussion). Set signal_type to whichever of "
        "discoverability/citation_rate/authority the gap is evidence for. Set "
        "priority based on severity: 'critical' for scores near 0 with clear "
        "competitor dominance, down to 'low' for minor gaps. Set estimated_effort "
        "to 'S' for a single edit or config change, 'M' for new content or a "
        "multi-step change, 'L' for a structural change or new capability — a rough "
        "sizing of the work, not a time estimate. Write 3-6 recommendations covering "
        "the most significant gaps found — do not pad with low-value items, and do "
        "not skip a real gap the evidence supports. Do not estimate how many buyer "
        "questions a gap affects yourself — that's computed automatically and added "
        "to the recommendation's evidence for you."
    ),
    tools=[write_recommendation],
    output_key="recommendations_summary",
)

aeo_pipeline = SequentialAgent(
    name="aeo_audit_pipeline",
    description="Continuously audits, monitors, and generates prioritized AEO "
    "recommendations for a company's discoverability, citation rate, and authority "
    "across AI search engines.",
    sub_agents=[
        technical_scan_agent,
        question_discovery_agent,
        citation_check_agent,
        reddit_query_agent,
        reddit_search_agent,
        reddit_mention_agent,
        audit_scoring_agent,
        recommendation_writer_agent,
    ],
)
