"""The receptionist agent.

Holds the rendered system prompt and the skeleton tool set. Business-specific
content is already baked into ``instructions`` by the prompt loader, so this
class stays generic across businesses.
"""

from __future__ import annotations

from livekit.agents import Agent

from src.agent.tools import RECEPTIONIST_TOOLS
from src.domain import BusinessConfig


class ReceptionistAgent(Agent):
    def __init__(self, *, instructions: str, business: BusinessConfig) -> None:
        super().__init__(instructions=instructions, tools=RECEPTIONIST_TOOLS)
        self._business = business

    async def on_enter(self) -> None:
        """Greet the caller as soon as the session starts (voice-agent.md)."""

        greeting = self._business.greeting
        if greeting:
            # A fixed greeting line stays on-brand and avoids an LLM round-trip.
            self.session.say(greeting)
        else:
            # One short, generated opener. Instructions, not a scripted string,
            # so it reads naturally in the agent's voice.
            self.session.generate_reply(
                instructions=(
                    f"Greet the caller in one short, warm sentence as "
                    f"{self._business.agent_name} at {self._business.name}, "
                    f"and ask how you can help. Do not list services."
                )
            )
