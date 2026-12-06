"""Domain error hierarchy (coding-standards.md).

Services raise these. Tools translate them into speakable results; the API
translates them into the error envelope. A ``speakable`` message is safe to say
to the caller — it never leaks SQL, stack traces or vendor error text.
"""

from __future__ import annotations


class DomainError(Exception):
    """Base class for expected business errors.

    ``speakable`` is a caller-facing sentence. If not given, the technical
    message is reused — so always pass ``speakable`` for anything a caller might
    hear.
    """

    code: str = "domain_error"

    def __init__(self, message: str, *, speakable: str | None = None) -> None:
        super().__init__(message)
        self.speakable = speakable or message


class NotFoundError(DomainError):
    code = "not_found"


class SlotUnavailableError(DomainError):
    code = "slot_unavailable"


class VerificationRequiredError(DomainError):
    code = "verification_required"


class IntegrationError(DomainError):
    """A calendar, SMS or other external system failed."""

    code = "integration_error"


class ValidationError(DomainError):
    """Input failed a business-rule validation (distinct from HTTP 422)."""

    code = "validation_error"
