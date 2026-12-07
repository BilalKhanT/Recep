"""FastAPI application: the system's non-voice surface (api-design.md).

The DB pool and shared clients are created in the lifespan and stored on
``app.state`` — created once, not per request.
"""

from __future__ import annotations

import secrets
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from starlette.middleware.base import RequestResponseEndpoint
from starlette.responses import Response

from src.api.envelopes import register_exception_handlers
from src.api.routers import health, tokens
from src.config import get_settings
from src.db.engine import get_database
from src.observability.logging import bind_call_context, clear_call_context, configure_logging


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
    settings = get_settings()
    configure_logging(level=settings.log_level, json_output=settings.log_json)
    app.state.db = get_database(
        settings.database_url, statement_timeout_s=settings.db_statement_timeout_s
    )
    try:
        yield
    finally:
        await app.state.db.dispose()


app = FastAPI(title="recep API", version="0.1.0", lifespan=lifespan)

register_exception_handlers(app)
app.include_router(health.router)
app.include_router(tokens.router)


@app.middleware("http")
async def request_id_middleware(request: Request, call_next: RequestResponseEndpoint) -> Response:
    request_id = request.headers.get("x-request-id") or secrets.token_hex(8)
    bind_call_context(call_id=request_id, request_id=request_id)
    try:
        response = await call_next(request)
    finally:
        clear_call_context()
    response.headers["x-request-id"] = request_id
    return response
