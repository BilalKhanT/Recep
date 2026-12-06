"""Per-call mutable state (voice-agent.md#per-call-state).

One ``Userdata`` per call, attached to the ``AgentSession`` and read in tools
via ``context.userdata``. This is the deliberate exception to the immutability
rule: only tools and agent hooks mutate it, and only what tools need across
turns lives here — the chat history is not the state store.

``Userdata`` holds no LiveKit types, so it stays trivially unit-testable.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import TYPE_CHECKING

from src.domain import BusinessConfig, Caller, CallOutcome

if TYPE_CHECKING:
    from src.agent.deps import AgentDeps


@dataclass(frozen=True, slots=True)
class PendingAction:
    """A proposed write awaiting the caller's explicit yes.

    Placeholder for the skeleton. Phase 2 (scheduling) fills this with a booking
    proposal plus a read-back sentence; ``confirm_pending_action`` commits it
    and never re-takes the details as arguments.
    """

    kind: str  # 'booking' | 'reschedule' | 'cancellation'
    read_back: str


@dataclass(slots=True)
class Userdata:
    call_id: str
    business: BusinessConfig
    started_at: datetime
    deps: AgentDeps  # per-process services container (see agent/deps.py)
    channel: str = "web"  # 'sip' | 'web'
    caller_phone: str | None = None  # from SIP; None for web calls
    caller: Caller | None = None  # set after lookup / verification
    is_verified: bool = False
    pending: PendingAction | None = None  # proposed write awaiting "yes"
    outcome: CallOutcome = CallOutcome.IN_PROGRESS
    turn_count: int = 0
    tool_calls: dict[str, int] = field(default_factory=dict[str, int])
    ended_by: str | None = None

    def record_tool_call(self, name: str) -> None:
        self.tool_calls[name] = self.tool_calls.get(name, 0) + 1
