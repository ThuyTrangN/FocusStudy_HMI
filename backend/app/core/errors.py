from uuid import uuid4
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException
from pydantic import JsonValue
from .contracts import Model

class Error(Model):
    code: str
    message: str
    details: dict[str, JsonValue]
    request_id: str

class ErrorResponse(Model):
    error: Error

class Pending(Exception):
    pass

def unavailable(feature: str):
    return Pending(feature)

STUB_RESPONSES = {501: {"model": ErrorResponse, "description": "Placeholder. No data is changed."},
                  422: {"model": ErrorResponse, "description": "Invalid input."}}

def error_body(code, message, details, request_id):
    return ErrorResponse(error=Error(code=code, message=message, details=details,
                                     request_id=request_id)).model_dump()

def install_errors(app: FastAPI):
    @app.middleware("http")
    async def identify(request: Request, call_next):
        request.state.request_id = str(uuid4())
        response = await call_next(request)
        response.headers["X-Request-ID"] = request.state.request_id
        return response

    @app.exception_handler(Pending)
    async def pending(request, exc):
        return JSONResponse(error_body("NOT_IMPLEMENTED", "Chức năng chưa triển khai.",
                                       {"feature": str(exc)}, request.state.request_id), 501)

    @app.exception_handler(RequestValidationError)
    async def invalid(request, exc):
        issues = [{"loc": list(e["loc"]), "type": e["type"]} for e in exc.errors()]
        return JSONResponse(error_body("VALIDATION_ERROR", "Dữ liệu không hợp lệ.",
                                       {"issues": issues}, request.state.request_id), 422)

    @app.exception_handler(HTTPException)
    async def http_error(request, exc):
        return JSONResponse(error_body("HTTP_ERROR", str(exc.detail), {}, request.state.request_id),
                            exc.status_code, headers=exc.headers)

    @app.exception_handler(Exception)
    async def server_error(request, exc):
        return JSONResponse(error_body("INTERNAL_ERROR", "Lỗi máy chủ.", {}, request.state.request_id), 500)
