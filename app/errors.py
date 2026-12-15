from http import HTTPStatus

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

PROBLEM_JSON = "application/problem+json"


def problem_responses(*statuses: int):
    return {
        status: {
            "description": HTTPStatus(status).phrase,
            "content": {PROBLEM_JSON: {"schema": {"type": "object"}}},
        }
        for status in statuses
    }


def problem(request: Request, status: int, detail: str, *, headers=None, errors=None):
    content = {
        "type": "about:blank",
        "title": HTTPStatus(status).phrase,
        "status": status,
        "detail": detail,
        "instance": request.url.path,
    }
    if errors is not None:
        content["errors"] = errors
    return JSONResponse(content, status_code=status, headers=headers, media_type=PROBLEM_JSON)


def install_error_handlers(app: FastAPI):
    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException):
        return problem(request, exc.status_code, exc.detail, headers=exc.headers)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        errors = [
            {"location": error["loc"], "message": error["msg"], "code": error["type"]}
            for error in exc.errors()
        ]
        return problem(request, 422, "Request validation failed", errors=errors)

    @app.exception_handler(Exception)
    async def server_error(request: Request, exc: Exception):
        return problem(request, 500, "An unexpected error occurred")
