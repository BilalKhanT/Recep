"""Shared FastAPI dependencies: settings, database, admin auth.

The database is created in the app lifespan and stored on ``app.state``; these
dependencies read it from the request, never from a module-level global with a
live connection (tools-and-services.md).
"""

from __future__ import annotations

import hmac
from typing import Annotated

from fastapi import Depends, Header, HTTPException, Request

from src.config import Settings, get_settings
from src.db.engine import Database


def settings_dep() -> Settings:
    return get_settings()


SettingsDep = Annotated[Settings, Depends(settings_dep)]


def db_dep(request: Request) -> Database:
    db = getattr(request.app.state, "db", None)
    if db is None:  # pragma: no cover - misconfiguration
        raise HTTPException(status_code=503, detail="database not ready")
    return db


DatabaseDep = Annotated[Database, Depends(db_dep)]


def require_admin(
    settings: SettingsDep,
    authorization: Annotated[str | None, Header()] = None,
) -> None:
    """Bearer-token admin auth. Constant-time compare to resist timing attacks."""

    expected = settings.admin_api_key.get_secret_value()
    if not expected:  # pragma: no cover - misconfiguration
        raise HTTPException(status_code=503, detail="admin auth not configured")
    token = ""
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:]
    if not hmac.compare_digest(token, expected):
        raise HTTPException(status_code=401, detail="unauthenticated")


AdminDep = Annotated[None, Depends(require_admin)]
