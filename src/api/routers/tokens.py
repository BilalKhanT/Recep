"""Client token issuance (api-design.md).

Issues a short-lived LiveKit token scoped to one room and identity, and
dispatches the agent to that room via room configuration. The LiveKit API
secret never leaves the server; clients get scoped tokens only.
"""

from __future__ import annotations

import secrets
from datetime import timedelta

from fastapi import APIRouter, Request, Response
from livekit import api as lkapi
from pydantic import BaseModel, ConfigDict, Field

from src.api.deps import SettingsDep
from src.api.envelopes import success
from src.api.ratelimit import SlidingWindowRateLimiter

router = APIRouter(prefix="/api/v1", tags=["tokens"])

# Public endpoint — protect it. 10 tokens per minute per client IP.
_limiter = SlidingWindowRateLimiter(limit=10, window_s=60.0)

_TOKEN_TTL = timedelta(minutes=15)


class TokenRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    identity: str = Field(min_length=1, max_length=128)
    name: str | None = Field(default=None, max_length=128)


class TokenData(BaseModel):
    token: str
    url: str
    room: str
    identity: str


@router.post("/tokens", status_code=201)
async def create_token(
    body: TokenRequest,
    settings: SettingsDep,
    request: Request,
    response: Response,
) -> dict[str, object]:
    client_ip = request.client.host if request.client else "unknown"
    verdict = _limiter.check(client_ip)
    if not verdict.allowed:
        response.status_code = 429
        response.headers["Retry-After"] = str(verdict.retry_after_s)
        return {
            "error": {
                "code": "rate_limited",
                "message": "Too many token requests. Try again shortly.",
                "details": [],
            }
        }

    room = f"call-{secrets.token_hex(8)}"
    grant = lkapi.VideoGrants(
        room_join=True,
        room=room,
        can_publish=True,
        can_subscribe=True,
    )
    room_config = lkapi.RoomConfiguration(
        agents=[lkapi.RoomAgentDispatch(agent_name=settings.livekit_agent_name)]
    )
    token = (
        lkapi.AccessToken(
            settings.livekit_api_key.get_secret_value(),
            settings.livekit_api_secret.get_secret_value(),
        )
        .with_identity(body.identity)
        .with_name(body.name or body.identity)
        .with_grants(grant)
        .with_room_config(room_config)
        .with_ttl(_TOKEN_TTL)
        .to_jwt()
    )

    return success(
        TokenData(
            token=token, url=settings.livekit_url, room=room, identity=body.identity
        ).model_dump()
    )
