"""Factory helpers for tests. Fake data only (testing-practices.md)."""

from __future__ import annotations

from src.domain import BusinessConfig, Caller, FaqItem


def make_business(
    *,
    name: str = "Bright Smile Dental",
    business_type: str = "dental clinic",
    timezone: str = "America/New_York",
    agent_name: str = "Alex",
    faq: tuple[FaqItem, ...] = (
        FaqItem("What are your hours?", "We're open weekdays from nine to five."),
        FaqItem(
            "Where are you located?", "We're on Main Street, with free parking behind the building."
        ),
    ),
    **overrides: object,
) -> BusinessConfig:
    base: dict[str, object] = {
        "id": 1,
        "slug": "bright-smile",
        "name": name,
        "business_type": business_type,
        "timezone": timezone,
        "agent_name": agent_name,
        "greeting": None,
        "faq": faq,
        "phone_e164": "+15550100000",
    }
    base.update(overrides)
    return BusinessConfig(**base)  # type: ignore[arg-type]


def make_caller(
    *,
    id: int = 1,
    phone_e164: str = "+15550100123",
    name: str | None = "Sam",
    email: str | None = None,
) -> Caller:
    return Caller(id=id, phone_e164=phone_e164, name=name, email=email)
