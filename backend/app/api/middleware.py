"""ASGI middleware that must run before (or around) the routes.

* ``BodySizeLimitMiddleware``: Starlette spools a whole multipart body to disk before a route
  runs, so the size limit has to be enforced while the body is being received.
* ``SafeErrorMiddleware``: turns any unexpected exception into a generic JSON 500 and logs only
  the exception *type*, because an exception message may quote resume content and uvicorn would
  otherwise write the full traceback to the log.
"""

from __future__ import annotations

import logging

from fastapi import HTTPException
from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.errors import AppError

logger = logging.getLogger("skillbridge.api")


def _json_error(code: str, status_code: int | None = None) -> JSONResponse:
    error = AppError(code, status_code=status_code)
    return JSONResponse(
        {"code": error.code, "message": error.message}, status_code=error.status_code
    )


class BodySizeLimitMiddleware:
    def __init__(self, app: ASGIApp, max_body_bytes: int) -> None:
        self.app = app
        self.max_body_bytes = max_body_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        declared = Headers(scope=scope).get("content-length")
        if declared is not None and declared.isdigit() and int(declared) > self.max_body_bytes:
            await _json_error("file_too_large")(scope, receive, send)
            return

        received = 0

        async def limited_receive() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > self.max_body_bytes:
                    # An HTTPException passes straight through FastAPI's body parsing.
                    raise HTTPException(status_code=413)
            return message

        await self.app(scope, limited_receive, send)


class SafeErrorMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        started = False

        async def tracking_send(message: Message) -> None:
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
            await send(message)

        try:
            await self.app(scope, receive, tracking_send)
        except Exception as exc:
            logger.error("unhandled error: %s", type(exc).__name__)
            if not started:
                await _json_error("internal_error")(scope, receive, send)
