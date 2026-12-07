"""Turn-detector factory.

Uses ``livekit.agents.inference.TurnDetector`` (the non-deprecated semantic
end-of-turn model) with local fallback, so turns are detected even if the
inference gateway is unreachable. Paired with VAD in the session
(voice-agent.md: semantic turn detector plus VAD).
"""

from __future__ import annotations

from livekit.agents import inference


def get_turn_detector() -> inference.TurnDetector:
    return inference.TurnDetector(local_fallback=True)
