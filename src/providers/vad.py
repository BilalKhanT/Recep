"""VAD factory (Silero). Loaded once per process in prewarm, never per call."""

from __future__ import annotations

from typing import Literal

from livekit.agents import vad as vad_base
from livekit.plugins import silero


def get_vad(*, sample_rate: Literal[8000, 16000] = 16000) -> vad_base.VAD:
    """Load the Silero VAD model.

    Expensive to load, cheap to reuse — call this in the server's ``setup_fnc``
    (prewarm) and stash the result on the job process, not per call
    (coding-standards.md). Use ``sample_rate=8000`` for telephony.
    """

    return silero.VAD.load(sample_rate=sample_rate)
