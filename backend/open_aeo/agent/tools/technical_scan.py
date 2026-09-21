"""Real-evidence technical/structured-data/entity checks against the company's own
domain. Deliberately not LLM speculation: these are direct HTTP checks (via
_site_fetch.fetch_site_signals), grounding the technical_seo / structured_data /
entity_optimization surfaces in fact.

Also captures page content signals (title, meta description, OG description, a body
text excerpt) from the same homepage fetch — reused downstream by reddit_query_agent
and question_discovery_agent to infer what the business does, without a second crawl
of the same page. A best-effort Wikipedia summary is folded in the same way, via
knowledge_graph_client's shared resolution logic — this pipeline has no sameAs
evidence to work from (no schema_parser stage), so it only ever uses the
domain-verified search path, never the unverified name-guess tier.
"""

from google.adk.tools.tool_context import ToolContext

from open_aeo.agent.tools._site_fetch import fetch_site_signals
from open_aeo.audit.engines.knowledge_graph_client import fetch_wikipedia_extract

WIKIPEDIA_EXTRACT_MAX_CHARS = 800


def scan_site(tool_context: ToolContext) -> dict:
    """Scans the company's domain for robots.txt, sitemap.xml, JSON-LD structured
    data, an llms.txt file, and homepage content signals. Writes real findings, not
    LLM guesses, into state.
    """
    domain = tool_context.state["company_domain"]
    company_name = tool_context.state["company_name"]

    findings = fetch_site_signals(domain)

    try:
        wikipedia_extract = fetch_wikipedia_extract(company_name, domain)
    except Exception:  # noqa: BLE001 - a Wikipedia lookup failure shouldn't fail the whole scan
        wikipedia_extract = None
    findings["wikipedia_extract"] = (wikipedia_extract or "")[:WIKIPEDIA_EXTRACT_MAX_CHARS]

    tool_context.state["technical_findings"] = findings
    return findings
