"""Custom application exceptions and global FastAPI exception handlers.

Every error response follows the unified envelope:
    {"error": {"code": "STRING_CODE", "message": "...", "details": {...}}}
"""

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger("docsearch.errors")


class AppError(Exception):
    """Base exception for domain and validation errors returned as structured JSON."""

    def __init__(
        self,
        code: str,
        message: str,
        status_code: int = 400,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details or {}


class DocumentNotFoundError(AppError):
    def __init__(self, doc_id: int) -> None:
        super().__init__(
            code="DOCUMENT_NOT_FOUND",
            message=f"Document with ID {doc_id} was not found.",
            status_code=404,
            details={"document_id": doc_id},
        )


class DuplicateDocumentError(AppError):
    def __init__(self, message: str, field: str, value: str | None = None) -> None:
        details: dict[str, Any] = {"field": field}
        if value is not None:
            details["value"] = value
        super().__init__(
            code="DUPLICATE_DOCUMENT",
            message=message,
            status_code=409,
            details=details,
        )


class EmptyQueryError(AppError):
    def __init__(self) -> None:
        super().__init__(
            code="EMPTY_QUERY",
            message="Search query cannot be empty or contain only whitespace.",
            status_code=400,
            details={"hint": "Enter at least one descriptive keyword or question."},
        )


class QueryTooShortError(AppError):
    def __init__(self, reason: str, original_query: str) -> None:
        super().__init__(
            code="QUERY_TOO_SHORT",
            message=reason,
            status_code=400,
            details={
                "query": original_query,
                "hint": "Try a specific topic such as 'database indexing', 'password reset', or 'remote work policy'.",
            },
        )


class QueryTooLongError(AppError):
    def __init__(self, length: int, max_length: int = 500) -> None:
        super().__init__(
            code="QUERY_TOO_LONG",
            message=f"Query is too long ({length} characters). Maximum allowed is {max_length} characters.",
            status_code=400,
            details={"length": length, "max_length": max_length},
        )


def error_response(
    status_code: int,
    code: str,
    message: str,
    details: dict[str, Any] | None = None,
) -> JSONResponse:
    """Build a consistent JSON error payload."""
    return JSONResponse(
        status_code=status_code,
        content={
            "error": {
                "code": code,
                "message": message,
                "details": details or {},
            }
        },
    )


def _format_validation_errors(exc: RequestValidationError) -> tuple[str, dict[str, Any]]:
    """Convert Pydantic/FastAPI validation errors into readable field messages."""
    field_errors: list[dict[str, str]] = []
    readable_parts: list[str] = []

    for err in exc.errors():
        loc = [str(part) for part in err.get("loc", []) if part not in ("body", "query", "path")]
        field_name = ".".join(loc) if loc else "request"
        msg = err.get("msg", "Invalid value")
        # Clean up Pydantic's default 'Value error, ' prefix
        if msg.startswith("Value error, "):
            msg = msg[len("Value error, "):]
        field_errors.append({"field": field_name, "message": msg, "type": err.get("type", "value_error")})
        readable_parts.append(f"{field_name}: {msg}")

    summary = "Validation failed: " + "; ".join(readable_parts) if readable_parts else "Validation failed."
    return summary, {"fields": field_errors}


def register_exception_handlers(app: FastAPI) -> None:
    """Attach global exception handlers so all errors return the unified JSON format."""

    @app.exception_handler(AppError)
    async def handle_app_error(_request: Request, exc: AppError) -> JSONResponse:
        return error_response(
            status_code=exc.status_code,
            code=exc.code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(_request: Request, exc: RequestValidationError) -> JSONResponse:
        message, details = _format_validation_errors(exc)
        return error_response(
            status_code=422,
            code="VALIDATION_ERROR",
            message=message,
            details=details,
        )

    # Registered on Starlette's HTTPException (FastAPI's subclasses it) so that
    # unknown routes (404) and wrong methods (405) also use the unified envelope.
    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(_request: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = "HTTP_ERROR"
        if exc.status_code == 404:
            code = "NOT_FOUND"
        elif exc.status_code == 400:
            code = "BAD_REQUEST"
        elif exc.status_code == 405:
            code = "METHOD_NOT_ALLOWED"
        return error_response(
            status_code=exc.status_code,
            code=code,
            message=str(exc.detail),
            details={},
        )

    @app.exception_handler(IntegrityError)
    async def handle_integrity_error(_request: Request, exc: IntegrityError) -> JSONResponse:
        # A UNIQUE constraint violation (e.g. two concurrent inserts with the same name or
        # content) is a data conflict, not an outage: report it as 409 instead of 503.
        logger.warning("Integrity constraint violation: %s", exc.orig)
        return error_response(
            status_code=409,
            code="DUPLICATE_DOCUMENT",
            message="A document with the same name or identical content already exists.",
            details={},
        )

    @app.exception_handler(SQLAlchemyError)
    async def handle_database_error(_request: Request, exc: SQLAlchemyError) -> JSONResponse:
        # Log full exception server-side, never expose internal DB details or tracebacks to client
        logger.exception("Database error encountered: %s", exc)
        return error_response(
            status_code=503,
            code="DATABASE_UNAVAILABLE",
            message="The document database is temporarily unavailable. Please try again later.",
            details={},
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(_request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled unexpected error: %s", exc)
        return error_response(
            status_code=500,
            code="INTERNAL_ERROR",
            message="An unexpected internal error occurred.",
            details={},
        )
