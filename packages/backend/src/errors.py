"""One error shape for every response (issue #23).

Every error body is:

    {"error": {"code": "insufficient_credits", "message": "...", "details": {...}}}

`code` is a stable machine code the apps switch on; `message` is safe to show;
`details` is an object with extra fields (limits, balances; `fields` for validation errors) or null.
"""

from __future__ import annotations

import logging
from typing import Any, Optional

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger(__name__)

# Code used when a route raises HTTPException with a plain string detail
DEFAULT_CODES = {
    400: "bad_request",
    401: "unauthorized",
    402: "payment_required",
    403: "forbidden",
    404: "not_found",
    405: "method_not_allowed",
    409: "conflict",
    410: "gone",
    413: "payload_too_large",
    415: "unsupported_media_type",
    422: "validation_error",
    426: "upgrade_required",
    429: "rate_limited",
    500: "internal_error",
    502: "bad_gateway",
    503: "service_unavailable",
}


class ErrorBody(BaseModel):
    code: str
    message: str
    details: Optional[dict[str, Any]] = None  # always an object (or null) so typed clients can model it


class ErrorResponse(BaseModel):
    """Shape of every error response."""

    error: ErrorBody


class ApiError(HTTPException):
    """HTTPException with a machine code. Extra keyword arguments go to details."""

    def __init__(self, status_code: int, code: str, message: str, headers: Optional[dict] = None, **details):
        super().__init__(status_code=status_code,
                         detail={"code": code, "message": message, **details},
                         headers=headers)
        self.code = code


def error_payload(status_code: int, detail: Any) -> dict:
    """Turn an HTTPException detail (string, dict with code/message, or anything) into the error shape."""
    code = DEFAULT_CODES.get(status_code, "error")
    message = None
    details: Any = None
    if isinstance(detail, dict):
        detail = dict(detail)
        code = str(detail.pop("code", code))
        message = detail.pop("message", None)
        extra = detail.pop("details", None)
        details = extra if extra is not None else (detail or None)
    elif isinstance(detail, str):
        message = detail
    elif detail is not None:
        details = {"value": detail}
    if not message:
        message = code.replace("_", " ").capitalize()
    return {"error": {"code": code, "message": str(message), "details": details}}


def error_response(status_code: int, code: str, message: str, details: Any = None,
                   headers: Optional[dict] = None) -> JSONResponse:
    return JSONResponse(status_code=status_code,
                        content={"error": {"code": code, "message": message, "details": details}},
                        headers=headers)


def _validation_message(errors: list) -> str:
    parts = []
    for e in errors[:5]:
        loc = ".".join(str(p) for p in e.get("loc", []) if p not in ("body", "query", "path", "header", "form"))
        msg = str(e.get("msg", "")).replace("Value error, ", "")
        parts.append(f"{loc}: {msg}" if loc else msg)
    return "; ".join(parts) or "Invalid request"


def _jsonable_errors(errors: list) -> list:
    out = []
    for e in errors:
        item = {"loc": list(e.get("loc", [])), "msg": str(e.get("msg", "")).replace("Value error, ", ""),
                "type": e.get("type")}
        out.append(item)
    return out


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(request: Request, exc: StarletteHTTPException):
        return JSONResponse(status_code=exc.status_code, content=error_payload(exc.status_code, exc.detail),
                            headers=getattr(exc, "headers", None))

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(request: Request, exc: RequestValidationError):
        errors = exc.errors()
        return error_response(422, "validation_error", _validation_message(errors), {"fields": _jsonable_errors(errors)})

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception):
        logger.exception("Unhandled error on %s %s", request.method, request.url.path)
        return error_response(500, "internal_error", "Something went wrong. Please try again.")


# OpenAPI: document the error shape on every route
ERROR_RESPONSES = {
    status: {"model": ErrorResponse, "description": DEFAULT_CODES[status].replace("_", " ")}
    for status in (400, 401, 402, 403, 404, 409, 413, 422, 429)
}
