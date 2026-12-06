"""Liveness and readiness probes (api-design.md)."""

from __future__ import annotations

from fastapi import APIRouter, Response

from src.api.deps import DatabaseDep

router = APIRouter(tags=["health"])


@router.get("/healthz")
async def healthz() -> dict[str, str]:
    """Liveness: the process is up. No dependencies checked."""

    return {"status": "ok"}


@router.get("/readyz")
async def readyz(db: DatabaseDep, response: Response) -> dict[str, object]:
    """Readiness: required dependencies (the database) are reachable."""

    checks: dict[str, bool] = {}
    try:
        checks["database"] = await db.ping()
    except Exception:
        checks["database"] = False

    ready = all(checks.values())
    if not ready:
        response.status_code = 503
    return {"status": "ready" if ready else "not_ready", "checks": checks}
