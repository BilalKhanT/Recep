"""The system prompt renders fully, strictly, and in spoken forms."""

from __future__ import annotations

import re
from datetime import UTC, datetime

import pytest
from src.agent.prompts.loader import (
    _StrictMap,
    context_from_business,
    render_system_prompt,
    system_prompt_version,
)

from tests.factories import make_business, make_caller


def _render(**ctx_overrides: object) -> str:
    business = make_business()
    # 2026-12-08 is a Tuesday; 20:30 UTC = 3:30 PM in America/New_York.
    now = datetime(2026, 12, 8, 20, 30, tzinfo=UTC)
    ctx = context_from_business(business, now=now, caller=make_caller())
    return render_system_prompt(ctx)


def test_renders_business_identity_and_faq() -> None:
    out = _render()
    assert "Alex" in out
    assert "Bright Smile Dental" in out
    assert "free parking" in out  # FAQ embedded into the prompt


def test_injects_local_date_and_time() -> None:
    out = _render()
    assert "2026-12-08" in out  # ISO form present
    assert "the 8th of December" in out  # spoken date
    assert "3:30 in the afternoon" in out  # tz-converted spoken time


def test_no_unresolved_placeholders_remain() -> None:
    out = _render()
    # No leftover single-brace template markers like {foo}.
    assert not re.search(r"\{[a-z_]+\}", out)


def test_version_is_parsed_from_frontmatter() -> None:
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}\.\d+", system_prompt_version())


def test_strict_map_raises_on_missing_variable() -> None:
    with pytest.raises(KeyError, match="undefined variable"):
        "{nope}".format_map(_StrictMap({}))
