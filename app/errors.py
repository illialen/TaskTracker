from http import HTTPStatus

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

PROBLEM_JSON = "application/problem+json"
PROBLEM_DETAILS = {
    400: "The request body or multipart message could not be parsed",
    401: "A valid credential or an active session is required",
    403: "Your role or relationship to the resource does not permit this operation",
    404: "The resource or a required related record could not be found",
    409: "The change conflicts with related records or the current database state",
    413: "The attachment or multipart request exceeded its size limit",
    415: "The filename, media type or file content is unsupported",
    422: "A request parameter, field or attachment failed validation",
    502: "An external service returned an unexpected response",
    503: "A service or resource is temporarily unavailable",
}


def problem_responses(*statuses: int):
    return {
        status: {
            "description": PROBLEM_DETAILS[status],
            "content": {
                PROBLEM_JSON: {
                    "schema": {
                        "type": "object",
                        "required": ["type", "title", "status", "detail", "instance"],
                        "properties": {
                            "type": {"type": "string"},
                            "title": {"type": "string"},
                            "status": {"type": "integer"},
                            "detail": {"type": "string"},
                            "instance": {"type": "string"},
                            "errors": {
                                "type": "array",
                                "description": "Field locations, messages and validation codes when available.",
                                "items": {"type": "object"},
                            },
                        },
                    },
                    "example": {
                        "type": "about:blank",
                        "title": HTTPStatus(status).phrase,
                        "status": status,
                        "detail": PROBLEM_DETAILS[status],
                        "instance": "/tasks/3/attachments",
                    },
                },
            },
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
