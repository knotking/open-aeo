"""Reads this property's already-collected Grounding Loop data (ICPs/personas,
competitive signals, Voice-of-Customer summary) into one combined shape for the
positioning-writer stage to synthesize from — a single read, not three separate
{state_key} template substitutions in the instruction.
"""

from google.adk.tools.tool_context import ToolContext

from open_aeo.core import service


def load_grounding_context(tool_context: ToolContext) -> dict:
    """Loads this property's ICPs (with personas), competitive signals, and
    latest Voice-of-Customer summary. Writes the combined shape into session
    state as 'grounding_context' and returns it.
    """
    property_id = tool_context.state["property_id"]
    context = {
        "icps": service.list_icps_for_property(property_id),
        "competitive_signals": service.list_competitive_signals_for_property(property_id),
        "voice_of_customer": service.get_latest_voc_summary(property_id),
    }
    tool_context.state["grounding_context"] = context
    return context
