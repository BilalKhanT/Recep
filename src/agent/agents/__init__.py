"""Agent subclasses. One receptionist for now; specialists split out later
only if the prompt or tool list grows enough to hurt accuracy (voice-agent.md)."""

from src.agent.agents.receptionist import ReceptionistAgent

__all__ = ["ReceptionistAgent"]
