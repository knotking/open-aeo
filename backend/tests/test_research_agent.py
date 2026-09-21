"""Structural assembly checks for the Grounding Loop pipeline — mirrors how
aeo_pipeline's structure is implicitly covered by test_pipeline_stages_endpoint
(via /api/pipeline-stages); research_pipeline has no equivalent API surface (a
deliberate scope cut, see the plan doc), so this asserts the SequentialAgent's
shape directly instead.
"""

from open_aeo.agent.research_agent import (
    audience_site_scan_agent,
    competitive_signal_agent,
    research_pipeline,
    target_audience_agent,
    voice_of_customer_agent,
)


def test_research_pipeline_sub_agent_order():
    assert [a.name for a in research_pipeline.sub_agents] == [
        "audience_site_scan_agent",
        "target_audience_agent",
        "competitive_signal_agent",
        "voice_of_customer_agent",
    ]


def test_audience_site_scan_agent_only_has_scan_site_tool():
    tool_names = {t.func.__name__ if hasattr(t, "func") else t.__name__ for t in audience_site_scan_agent.tools}
    assert tool_names == {"scan_site"}


def test_target_audience_agent_has_audience_writer_tools():
    tool_names = {t.func.__name__ if hasattr(t, "func") else t.__name__ for t in target_audience_agent.tools}
    assert tool_names == {"write_icp", "write_persona"}


def test_competitive_signal_agent_has_research_and_writer_tools():
    tool_names = {t.func.__name__ if hasattr(t, "func") else t.__name__ for t in competitive_signal_agent.tools}
    assert tool_names == {"research_competitor", "write_competitive_signal"}


def test_voice_of_customer_agent_has_synthesis_and_writer_tools():
    tool_names = {t.func.__name__ if hasattr(t, "func") else t.__name__ for t in voice_of_customer_agent.tools}
    assert tool_names == {"load_reddit_history", "write_voc_summary"}
