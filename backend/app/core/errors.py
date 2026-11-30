"""FocusStudy Standard Error Handlers and Exceptions.

All API errors return a standardized response structure adhering to the project contracts:
{"error": {"code": "...", "message": "...", "details": {...}, "request_id": "..."}}
"""

from typing import Any
from uuid import uuid4
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException
from pydantic import JsonValue
from .contracts import Model


class Error(Model):
    """Normalized error payload."""

    code: str
    message: str
    details: dict[str, JsonValue]
    request_id: str


class ErrorResponse(Model):
    """Top-level error response envelope."""

    error: Error


class AppError(Exception):
    """Base application exception with explicit HTTP status and contract fields."""

    def __init__(
        self,
        code: str,
        message: str,
        status_code: int = 400,
        details: dict[str, Any] | None = None,
    ):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details or {}


class UnauthorizedError(AppError):
    """401 Unauthorized error."""

    def __init__(self, message: str = "Yêu cầu xác thực.", details: dict[str, Any] | None = None):
        super().__init__(code="UNAUTHORIZED", message=message, status_code=401, details=details)


class ForbiddenError(AppError):
    """403 Forbidden error."""

    def __init__(self, message: str = "Không có quyền truy cập.", details: dict[str, Any] | None = None):
        super().__init__(code="FORBIDDEN", message=message, status_code=403, details=details)


class NotFoundError(AppError):
    """404 Resource Not Found error."""

    def __init__(self, message: str = "Không tìm thấy tài nguyên.", details: dict[str, Any] | None = None):
        super().__init__(code="NOT_FOUND", message=message, status_code=404, details=details)


class ConflictError(AppError):
    """409 Conflict error for invalid state transitions, concurrent versions, or duplicates."""

    def __init__(
        self,
        message: str = "Xung đột trạng thái hoặc phiên bản.",
        code: str = "CONFLICT",
        details: dict[str, Any] | None = None,
    ):
        super().__init__(code=code, message=message, status_code=409, details=details)


class Pending(Exception):
    """Placeholder exception for unimplemented features (returns 501)."""

    pass


def unavailable(feature: str) -> Pending:
    """Return a Pending exception signaling an unimplemented feature."""
    return Pending(feature)


STUB_RESPONSES = {
    501: {"model": ErrorResponse, "description": "Placeholder. No data is changed."},
    422: {"model": ErrorResponse, "description": "Invalid input."},
    401: {"model": ErrorResponse, "description": "Authentication required or invalid session."},
    403: {"model": ErrorResponse, "description": "Forbidden or CSRF check failed."},
    404: {"model": ErrorResponse, "description": "Resource not found."},
    409: {"model": ErrorResponse, "description": "State or version conflict."},
}


def error_body(code: str, message: str, details: dict[str, Any], request_id: str) -> dict[str, Any]:
    """Serialize an error envelope dictionary."""
    return ErrorResponse(
        error=Error(code=code, message=message, details=details, request_id=request_id)
    ).model_dump()


def install_errors(app: FastAPI) -> None:
    """Install middleware and exception handlers for standard JSON error formatting."""

    @app.middleware("http")
    async def identify(request: Request, call_next):
        # Attach unique X-Request-ID for tracking across logs and responses
        request.state.request_id = str(uuid4())
        response = await call_next(request)
        response.headers["X-Request-ID"] = request.state.request_id
        return response

    @app.exception_handler(AppError)
    async def app_error_handler(request: Request, exc: AppError):
        req_id = getattr(request.state, "request_id", str(uuid4()))
        return JSONResponse(
            error_body(exc.code, exc.message, exc.details, req_id),
            status_code=exc.status_code,
        )

    @app.exception_handler(Pending)
    async def pending(request: Request, exc: Pending):
        req_id = getattr(request.state, "request_id", str(uuid4()))
        return JSONResponse(
            error_body("NOT_IMPLEMENTED", "Chức năng chưa triển khai.", {"feature": str(exc)}, req_id),
            status_code=501,
        )

    @app.exception_handler(RequestValidationError)
    async def invalid(request: Request, exc: RequestValidationError):
        req_id = getattr(request.state, "request_id", str(uuid4()))
        issues = [{"loc": list(e["loc"]), "type": e["type"]} for e in exc.errors()]
        return JSONResponse(
            error_body("VALIDATION_ERROR", "Dữ liệu không hợp lệ.", {"issues": issues}, req_id),
            status_code=422,
        )

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException):
        req_id = getattr(request.state, "request_id", str(uuid4()))
        detail_msg = exc.detail if isinstance(exc.detail, str) else "Lỗi HTTP."
        return JSONResponse(
            error_body("HTTP_ERROR", detail_msg, {}, req_id),
            status_code=exc.status_code,
            headers=exc.headers,
        )

    @app.exception_handler(Exception)
    async def server_error(request: Request, exc: Exception):
        req_id = getattr(request.state, "request_id", str(uuid4()))
        return JSONResponse(
            error_body("INTERNAL_ERROR", "Lỗi máy chủ.", {}, req_id),
            status_code=500,
        )
