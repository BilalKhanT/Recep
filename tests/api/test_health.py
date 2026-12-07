"""Health and readiness probes."""

from __future__ import annotations

import pytest
from httpx import AsyncClient


async def test_healthz_is_ok(client: AsyncClient) -> None:
    res = await client.get("/healthz")
    assert res.status_code == 200
    assert res.json() == {"status": "ok"}


async def test_readyz_ok_when_db_reachable(client: AsyncClient) -> None:
    res = await client.get("/readyz")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ready"
    assert body["checks"]["database"] is True


@pytest.mark.parametrize("db_healthy", [False])
async def test_readyz_503_when_db_down(client: AsyncClient) -> None:
    res = await client.get("/readyz")
    assert res.status_code == 503
    assert res.json()["checks"]["database"] is False
