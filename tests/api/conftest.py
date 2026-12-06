"""API test fixtures.

Runs the real FastAPI app with the database and settings dependencies overridden
by fakes, so route behaviour and envelopes are tested without a live DB or real
LiveKit credentials (testing-practices.md).
"""

from __future__ import annotations

from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient
from src.api.deps import db_dep, settings_dep
from src.api.main import app
from src.config import Settings


class _FakeDB:
    def __init__(self, *, healthy: bool = True) -> None:
        self._healthy = healthy

    async def ping(self) -> bool:
        if not self._healthy:
            raise RuntimeError("db down")
        return True


def _test_settings() -> Settings:
    # Dummy LiveKit creds so the token endpoint can mint a JWT in tests.
    return Settings(
        _env_file=None,  # type: ignore[call-arg]
        livekit_url="wss://test.livekit.cloud",
        livekit_api_key="devkey",  # type: ignore[arg-type]
        livekit_api_secret="devsecret-abcdefghijklmnopqrstuvwxyz012345",  # type: ignore[arg-type]
    )


@pytest.fixture
def db_healthy() -> bool:
    return True


@pytest.fixture
async def client(db_healthy: bool) -> AsyncIterator[AsyncClient]:
    app.dependency_overrides[db_dep] = lambda: _FakeDB(healthy=db_healthy)
    app.dependency_overrides[settings_dep] = _test_settings
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c
    app.dependency_overrides.clear()
