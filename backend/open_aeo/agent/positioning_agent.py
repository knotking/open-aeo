"""Assembles Positioning & Messaging as an ADK SequentialAgent of one stateless
sub-agent — the Phase 3 (docs/plan/architecture-plan.md) analog of
research_agent.py/aeo_agent.py. Explicitly triggered, separate from both other
pipelines (see agent/positioning_run.py): a positioning doc doesn't need to
regenerate on every AEO scan or every Grounding Loop research pass.

Unlike aeo_pipeline/research_pipeline, this is genuinely one stage — every input
is an already-collected Core read (no external HTTP fetch, no site crawl), so
there's nothing to split scanning from writing the way research_agent.py does.
Still wrapped in a SequentialAgent (not a bare LlmAgent) so agent/positioning_run.py
can reuse research_run.py's exact stage-tracking/event-loop shape.

Run-specific inputs (positioning_run_id, property_id, generated_at_change_log_id,
company_name, company_domain) are passed in via session initial state (see
agent/positioning_run.py) — generated_at_change_log_id is a Core read computed
before this pipeline ever runs, injected into the write tool without ever being
an LLM-facing parameter (see agent/tools/positioning_writer.py).
"""

from google.adk.agents import LlmAgent, SequentialAgent
from google.adk.models import Gemini

from open_aeo.agent.tools.positioning_context import load_grounding_context
from open_aeo.agent.tools.positioning_writer import write_positioning
from open_aeo.gemini_client import GEMINI_RETRY_OPTIONS

MODEL = Gemini(model="gemini-flash-latest", retry_options=GEMINI_RETRY_OPTIONS)

positioning_writer_agent = LlmAgent(
    name="positioning_writer_agent",
    model=MODEL,
    description="Synthesizes this property's Grounding Loop data (ICPs/personas, "
    "competitive signals, Voice of Customer) into a value proposition and "
    "evidence-grounded differentiation messaging.",
    instruction=(
        "Call load_grounding_context exactly once to load this property's ICPs "
        "(with personas), competitive signals, and latest Voice-of-Customer "
        "summary — this is real, already-collected Core data, not something to "
        "re-research.\n\n"
        "If the loaded ICPs list is empty, say so plainly and do not call "
        "write_positioning — this pipeline should only ever be triggered after "
        "Grounding Loop research has run, but treat an empty result as a hard "
        "stop rather than inventing a positioning with no grounding.\n\n"
        "Otherwise, write a short, concrete value_proposition — what this "
        "company offers and to whom, grounded in the loaded ICPs.\n\n"
        "Then identify 2-4 differentiation_points. Each one MUST cite a "
        "specific piece of loaded evidence — a named competitor's actual gap "
        "found in competitive_signals (e.g. a competitor with no "
        "self-positioning found, or no comparison content found, or a low "
        "citation_share count), or a documented absence relative to what the "
        "ICPs/personas need. Do not write a differentiation point the loaded "
        "evidence doesn't actually support — if competitive_signals is empty, "
        "you may still write differentiation points grounded in ICP pain "
        "points instead, but do not fabricate a competitor comparison that "
        "isn't backed by a real signal.\n\n"
        "Then identify 2-3 messaging_pillars, each grounded in a specific pain "
        "point from a loaded ICP or persona (cite which one as evidence).\n\n"
        "If one ICP segment is clearly the primary target based on the "
        "evidence, set target_icp_id to its id from grounding_context; leave "
        "it unset if no single segment stands out.\n\n"
        "Finally, call write_positioning exactly once with everything above."
    ),
    tools=[load_grounding_context, write_positioning],
    output_key="positioning_summary",
)

positioning_pipeline = SequentialAgent(
    name="positioning_pipeline",
    description="Synthesizes a property's Grounding Loop data into a "
    "value-proposition-and-differentiation messaging doc, flaggable as stale "
    "when the underlying Grounding Loop data changes.",
    sub_agents=[positioning_writer_agent],
)
