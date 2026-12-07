"""Client token issuance: success, validation envelope, and dispatch."""

from __future__ import annotations

import base64
import json

from httpx import AsyncClient


def _decode_jwt_payload(token: str) -> dict[str, object]:
    payload_b64 = token.split(".")[1]
    payload_b64 += "=" * (-len(payload_b64) % 4)  # pad
    return json.loads(base64.urlsafe_b64decode(payload_b64))


async def test_create_token_returns_201_with_scoped_token(client: AsyncClient) -> None:
    res = await client.post("/api/v1/tokens", json={"identity": "web-user-1"})
    assert res.status_code == 201
    data = res.json()["data"]
    assert data["identity"] == "web-user-1"
    assert data["room"].startswith("call-")
    assert data["url"].startswith("wss://")

    claims = _decode_jwt_payload(data["token"])
    # Token is scoped to the generated room and dispatches our agent.
    assert claims["video"]["room"] == data["room"]
    assert claims["roomConfig"]["agents"][0]["agentName"]


async def test_create_token_rejects_unknown_fields(client: AsyncClient) -> None:
    res = await client.post("/api/v1/tokens", json={"identity": "x", "is_admin": True})
    assert res.status_code == 422
    body = res.json()
    assert body["error"]["code"] == "validation_error"
    assert body["error"]["details"]


async def test_create_token_requires_identity(client: AsyncClient) -> None:
    res = await client.post("/api/v1/tokens", json={})
    assert res.status_code == 422
    assert res.json()["error"]["code"] == "validation_error"
