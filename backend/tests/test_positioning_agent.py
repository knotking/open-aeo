"""Structural assembly checks for the Positioning & Messaging pipeline — mirrors
test_research_agent.py's approach. positioning_pipeline has no equivalent API
surface either (see the plan doc), so this asserts the SequentialAgent's shape
directly.
"""

from open_aeo.agent.positioning_agent import positioning_pipeline, positioning_writer_agent


def test_positioning_pipeline_is_a_single_stage():
    assert [a.name for a in positioning_pipeline.sub_agents] == ["positioning_writer_agent"]


def test_positioning_writer_agent_has_context_and_writer_tools():
    tool_names = {t.func.__name__ if hasattr(t, "func") else t.__name__ for t in positioning_writer_agent.tools}
    assert tool_names == {"load_grounding_context", "write_positioning"}
