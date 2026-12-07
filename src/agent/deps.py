"""Per-process dependency container for the agent worker.

Built once in the server's prewarm (``setup_fnc``) and reached by tools through
``Userdata.deps`` — never a module-level global with a live connection
(tools-and-services.md). Attaching it to ``Userdata`` keeps tools unit-testable:
a test injects a container backed by fakes.
"""

from __future__ import annotations

from dataclasses import dataclass

from src.config import Settings
from src.db.engine import Database, get_database
from src.services.availability import AvailabilityService
from src.services.booking import BookingService, VerificationService
from src.services.business import BusinessService
from src.services.calls import CallService
from src.services.messages import MessageService


@dataclass(frozen=True, slots=True)
class AgentDeps:
    db: Database
    business: BusinessService
    calls: CallService
    messages: MessageService
    availability: AvailabilityService
    booking: BookingService
    verification: VerificationService


def build_deps(settings: Settings) -> AgentDeps:
    db = get_database(settings.database_url, statement_timeout_s=settings.db_statement_timeout_s)
    availability = AvailabilityService(db)
    return AgentDeps(
        db=db,
        business=BusinessService(db),
        calls=CallService(db),
        messages=MessageService(db),
        availability=availability,
        booking=BookingService(db, availability),
        verification=VerificationService(db),
    )
