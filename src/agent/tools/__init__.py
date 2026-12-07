"""Function tools — thin adapters over services (tools-and-services.md)."""

from livekit.agents import llm

from src.agent.tools.booking import BOOKING_TOOLS
from src.agent.tools.common import (
    end_call,
    take_message,
    transfer_to_human,
)

# The receptionist's full tool set (<= 10; voice-agent.md). Split into
# specialist agents only if this grows past what one prompt handles well.
RECEPTIONIST_TOOLS: list[llm.Tool | llm.Toolset] = [
    *BOOKING_TOOLS,
    take_message,
    transfer_to_human,
    end_call,
]

__all__ = ["RECEPTIONIST_TOOLS", "end_call", "take_message", "transfer_to_human"]
