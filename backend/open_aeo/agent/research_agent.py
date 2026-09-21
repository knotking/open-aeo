"""Assembles the Grounding Loop as an ADK SequentialAgent of four stateless
sub-agents — the Phase 2 (docs/plan/architecture-plan.md) analog of aeo_agent.py's
aeo_pipeline. Explicitly triggered, separate from the AEO pipeline (see
agent/research_run.py): ICP/personas/competitive signals don't need to regenerate on
every AEO scan the way citation checks do.

Run-specific inputs (research_run_id, company_name, company_domain, competitors,
property_id, competitor_mention_summary, recommendation_titles) are passed in via
session initial state (see agent/research_run.py) and read by tools/instructions
through ToolContext.state / {state_key} templating, same convention as aeo_agent.py.
competitor_mention_summary and recommendation_titles are precomputed reads over data
the AEO pipeline already wrote (AuditFinding.competitor_mentioned,
Recommendation.title) — "informed by AEO's output" means reading those existing
Core rows, not re-deriving them here.
"""

from google.adk.agents import LlmAgent, SequentialAgent
from google.adk.models import Gemini

from open_aeo.agent.tools.audience_writer import write_icp, write_persona
from open_aeo.agent.tools.competitive_signal_writer import write_competitive_signal
from open_aeo.agent.tools.competitor_research import research_competitor
from open_aeo.agent.tools.technical_scan import scan_site
from open_aeo.agent.tools.voc_synthesis import load_reddit_history
from open_aeo.agent.tools.voc_writer import write_voc_summary
from open_aeo.gemini_client import GEMINI_RETRY_OPTIONS

MODEL = Gemini(model="gemini-flash-latest", retry_options=GEMINI_RETRY_OPTIONS)

audience_site_scan_agent = LlmAgent(
    name="audience_site_scan_agent",
    model=MODEL,
    description="Scans the audited company's own domain for content signals to "
    "ground ICP/persona inference in real crawled content.",
    instruction=(
        "Call the scan_site tool exactly once to check this company's domain for "
        "robots.txt, sitemap.xml, structured data (JSON-LD), an llms.txt file, and "
        "homepage content signals. After calling the tool, briefly summarize what "
        "the crawled content suggests this business does."
    ),
    tools=[scan_site],
    output_key="audience_technical_scan_summary",
)

target_audience_agent = LlmAgent(
    name="target_audience_agent",
    model=MODEL,
    description="Infers ideal-customer-profile segments and personas from crawled "
    "site content and this property's own recommendation history.",
    instruction=(
        "Crawled site content for this domain is available below (from "
        "technical_findings): {technical_findings}\n\n"
        "This property's own past recommendation titles (gaps the AEO agent has "
        "already found for this company — useful signal for what buyer needs "
        "aren't currently being met): {recommendation_titles}\n\n"
        "First, infer what this business does — the problem it solves, its product "
        "category, and realistic use cases — based on the crawled content (page "
        "title, meta description, structured data, visible text excerpt) and, when "
        "present, the wikipedia_extract field (an independent third-party summary — "
        "weight it at least as heavily as the site's own self-description).\n\n"
        "Then identify 1-3 distinct ideal-customer-profile segments. For each "
        "segment, call write_icp once with a segment_name, a prose description "
        "covering firmographics and problem fit, and a list of pain_points this "
        "product/category addresses for that segment. Do not invent a segment the "
        "crawled content and recommendation history don't actually support — 1 "
        "well-grounded segment beats 3 speculative ones.\n\n"
        "For each ICP segment you write, call write_persona 1-2 times using the "
        "icp_id write_icp returned, each with a name, role_title, a list of goals, "
        "and a list of pain_points specific to that persona (distinct from the "
        "segment's broader pain points)."
    ),
    tools=[write_icp, write_persona],
    output_key="target_audience_summary",
)

competitive_signal_agent = LlmAgent(
    name="competitive_signal_agent",
    model=MODEL,
    description="Gathers and records real, evidence-backed findings about each "
    "named competitor.",
    instruction=(
        "The competitors to research are: {competitors}\n\n"
        "This property's own accumulated citation-check history already shows how "
        "often each competitor gets mentioned instead of this company across past "
        "AEO scans (competitor_mention_summary, a name-to-count mapping — real, "
        "already-collected evidence, not something to re-research): "
        "{competitor_mention_summary}\n\n"
        "If the competitors list is empty, say so plainly and do not call any "
        "tool. Otherwise, for each competitor, call research_competitor once. Its "
        "result may come back skipped (no search credential configured) — if so, "
        "note that and move to the next competitor without writing anything for "
        "it.\n\n"
        "For each competitor with real evidence, call write_competitive_signal: "
        "once with signal_type='self_positioning' if self_positioning came back "
        "non-null (summarize their own stated positioning from page_title/"
        "meta_description/og_description), once with signal_type='comparison_"
        "presence' if comparison_urls is non-empty (summarize what kind of "
        "head-to-head content already exists, citing one of the URLs as "
        "source_url), and once with signal_type='citation_share' for any "
        "competitor present in competitor_mention_summary with a count > 0 "
        "(summarize using that real count — never estimate your own). Never call "
        "write_competitive_signal for a signal_type whose underlying evidence is "
        "missing or empty."
    ),
    tools=[research_competitor, write_competitive_signal],
    output_key="competitive_signal_summary",
)

voice_of_customer_agent = LlmAgent(
    name="voice_of_customer_agent",
    model=MODEL,
    description="Synthesizes this property's existing Reddit-mention history into "
    "a Voice-of-Customer summary — no new data collection, a rollup of what the "
    "AEO pipeline's reddit_mention_agent already found.",
    instruction=(
        "Call load_reddit_history exactly once. It returns deterministic counts "
        "(mention_count, sentiment_breakdown, top_alternatives) plus the raw "
        "mentions themselves — do not recompute or second-guess those counts.\n\n"
        "If mention_count is 0, say plainly that there's no Reddit mention history "
        "for this property yet, and do not call write_voc_summary.\n\n"
        "Otherwise, read through the raw mentions and identify 2-5 recurring "
        "themes — patterns you can point to at least one real mention as evidence "
        "for (e.g. 'frequently recommended as a free alternative to X', 'praised "
        "for Y in troubleshooting threads', 'absent from comparison threads where "
        "competitors get named'). Do not invent a theme with no supporting "
        "mention. Then call write_voc_summary once with those recurring_themes."
    ),
    tools=[load_reddit_history, write_voc_summary],
    output_key="voice_of_customer_summary",
)

research_pipeline = SequentialAgent(
    name="grounding_loop_pipeline",
    description="Populates the Core with real, evidence-backed competitive "
    "signals, ICP segments, personas, and a Voice-of-Customer rollup for a "
    "property — informed in part by the recommendation/citation data the AEO "
    "pipeline already produced for it.",
    sub_agents=[
        audience_site_scan_agent,
        target_audience_agent,
        competitive_signal_agent,
        voice_of_customer_agent,
    ],
)
