"""Phone masking keeps enough to debug while hiding the number."""

from __future__ import annotations

import pytest
from src.observability.logging import mask_phone


@pytest.mark.parametrize(
    ("raw", "expected_prefix"),
    [
        pytest.param("+15550100123", "+1555", id="e164-us"),
        pytest.param("+442071234567", "+44", id="e164-uk"),
    ],
)
def test_mask_phone_keeps_prefix_and_hides_middle(raw: str, expected_prefix: str) -> None:
    masked = mask_phone(raw)
    assert masked is not None
    assert masked.startswith(expected_prefix)
    assert "***" in masked
    # The full raw number must not survive in the masked form.
    assert raw not in masked


def test_mask_phone_passes_through_empty() -> None:
    assert mask_phone(None) is None
    assert mask_phone("") == ""
