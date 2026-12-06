"""Response envelopes and the single error handler (api-design.md).

Success:    {"data": {...}}
Collection: {"data": [...], "pagination": {...}}
Error:      {"error": {"code": ..., "message": ..., "details": [...]}}
"""

from __future__ import annotations

from typing import Any, TypeVar

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from src.observability.logging import get_logger
from src.services.errors import (
    DomainError,
    IntegrationError,
    NotFoundError,
    SlotUnavailableError,
    ValidationError,
    VerificationRequiredError,
)

T = TypeVar("T")

logger = get_logger("api")


class ErrorDetail(BaseModel):
    field: str | None = None
    code: str
    message: str


class ErrorBody(BaseModel):
    code: str
    message: str
    details: list[ErrorDetail] = []


class ErrorResponse(BaseModel):
    error: ErrorBody


class DataResponse[T](BaseModel):
    data: T


# DomainError subclass -> HTTP status (api-design.md).
_STATUS_BY_ERROR: dict[type[DomainError], int] = {
    NotFoundError: 404,
    SlotUnavailableError: 409,
    VerificationRequiredError: 403,
    ValidationError: 422,
    IntegrationError: 502,
}


def _error_json(
    status: int, code: str, message: str, details: list[ErrorDetail] | None = None
) -> JSONResponse:
    body = ErrorResponse(error=ErrorBody(code=code, message=message, details=details or []))
    return JSONResponse(status_code=status, content=body.model_dump())


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(DomainError)
    async def _domain(_: Request, exc: DomainError) -> JSONResponse:
        status = next((s for cls, s in _STATUS_BY_ERROR.items() if isinstance(exc, cls)), 500)
        # Never leak internals: 500s get a generic message.
        message = str(exc) if status != 500 else "An unexpected error occurred."
        if status >= 500:
            logger.error("domain_error_5xx", code=exc.code, error=str(exc))
        return _error_json(status, exc.code, message)

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        details = [
            ErrorDetail(
                field=".".join(str(p) for p in err.get("loc", []) if p != "body"),
                code=str(err.get("type", "invalid")),
                message=str(err.get("msg", "")),
            )
            for err in exc.errors()
        ]
        return _error_json(422, "validation_error", "Request validation failed", details)

    @app.exception_handler(Exception)
    async def _unexpected(_: Request, exc: Exception) -> JSONResponse:
        logger.error("unhandled_exception", error=str(exc), error_type=type(exc).__name__)
        return _error_json(500, "internal_error", "An unexpected error occurred.")


def success(data: Any) -> dict[str, Any]:
    return {"data": data}
