"""One shape for every response that is not a 2xx.

    {"error": {"code": "application_locked", "message": "..."}}

Validation errors add a "fields" list next to the code and message. Messages are
written for the developer calling the API. The words a customer sees are for the
app to decide.
"""

from __future__ import annotations

from http import HTTPStatus

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.models import ErrorDetail, ErrorResponse, FieldError


class ApiError(Exception):
    """Raise this anywhere in the app to send an error response."""

    def __init__(
        self, status_code: int, code: str, message: str, fields: list[FieldError] | None = None
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.fields = fields


def invalid(fields: list[FieldError]) -> ApiError:
    """The 422 for a request that is not valid, with what to change in each field."""
    return ApiError(
        422,
        "validation_error",
        "The request is not valid. The fields list says what to change.",
        fields,
    )


def register(app: FastAPI) -> None:
    app.add_exception_handler(ApiError, _api_error)
    app.add_exception_handler(RequestValidationError, _validation_error)
    app.add_exception_handler(HTTPException, _http_error)
    app.add_middleware(UnexpectedErrors)


def response(
    status_code: int,
    code: str,
    message: str,
    fields: list[FieldError] | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    """An error response in the usual shape.

    This is for code that cannot raise an ApiError. A middleware is one, because
    it runs outside the handlers that catch an ApiError.
    """
    body = ErrorResponse(error=ErrorDetail(code=code, message=message, fields=fields))
    return JSONResponse(
        body.model_dump(exclude_none=True), status_code=status_code, headers=headers
    )


async def _api_error(request: Request, error: ApiError) -> JSONResponse:
    return response(error.status_code, error.code, error.message, error.fields)


async def _validation_error(request: Request, error: RequestValidationError) -> JSONResponse:
    fields = [
        FieldError(field=_field_name(item), message=_field_message(request, item))
        for item in error.errors()
    ]
    return await _api_error(request, invalid(fields))


def _field_name(item: dict) -> str:
    """Turn the place a validation error points at into a name such as "details".

    The place is a tuple like ("body", "details"). A body that could not be read at
    all has no field name, so it is reported as "body".
    """
    location = item["loc"]
    if item["type"] == "json_invalid" or len(location) < 2:
        return str(location[0])
    return ".".join(str(part) for part in location[1:])


def _field_message(request: Request, item: dict) -> str:
    # fetch() sends a string body as text/plain unless it is told otherwise, and
    # then the body is not read as JSON at all. The usual message hides that.
    if item["loc"] == ("body",) and item["type"] != "missing" and not _sent_as_json(request):
        return (
            "The body was not read as JSON, because the request did not have the "
            'header "Content-Type: application/json".'
        )
    return item["msg"]


def _sent_as_json(request: Request) -> bool:
    """Whether the framework read the body as JSON.

    It does so for application/json and for types that end in +json, such as
    application/problem+json. Any other type is not read as JSON, even one with
    json in its name, such as text/json.
    """
    content_type = request.headers.get("content-type", "").partition(";")[0].strip().lower()
    main_type, _, subtype = content_type.partition("/")
    return main_type == "application" and (subtype == "json" or subtype.endswith("+json"))


async def _http_error(request: Request, error: HTTPException) -> JSONResponse:
    """Errors the framework raises itself, such as a route that does not exist."""
    if error.status_code == 404:
        message = (
            f"No route matches {request.method} {request.url.path}. "
            "Every route is under /api and has no trailing slash. "
            "The interactive docs are at /docs."
        )
    elif error.status_code == 405:
        message = f"{request.method} is not allowed on {request.url.path}."
    else:
        message = str(error.detail)
    code = HTTPStatus(error.status_code).phrase.lower().replace(" ", "_")
    return response(error.status_code, code, message, headers=error.headers)


class UnexpectedErrors:
    """Answers an error nobody planned for with a 500 in the usual shape.

    FastAPI's own handler for this sits outside every middleware, so its answer
    would miss the CORS headers and a browser calling the API directly could not
    read it. This one is added before the CORS middleware, which puts it inside.

    The error is raised again once the answer has gone, so the server still
    prints the traceback.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        started = False

        async def send_and_note(message: Message) -> None:
            nonlocal started
            started = started or message["type"] == "http.response.start"
            await send(message)

        try:
            await self.app(scope, receive, send_and_note)
        except Exception:
            # Once a response has started there is no way to send a different one.
            if not started:
                answer = response(
                    500,
                    "internal_error",
                    "The API hit an unexpected error. "
                    "The traceback is in the terminal running the API.",
                )
                await answer(scope, receive, send)
            raise
