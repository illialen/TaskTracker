import re

from starlette.requests import Request
from starlette.types import ASGIApp, Receive, Scope, Send

from app.errors import problem
from app.services.attachments import MAX_UPLOAD_BYTES

ATTACHMENT = re.compile(r"/tasks/[^/]+/attachments/?")


class RequestBodyLimit:
    def __init__(self, app: ASGIApp, *, max_bytes: int):
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request = Request(scope)
        limit = self.max_bytes
        if request.method == "POST" and ATTACHMENT.fullmatch(request.url.path):
            limit = min(limit, MAX_UPLOAD_BYTES)
        length = request.headers.get("content-length")
        if length is not None:
            if not length.isascii() or not length.isdecimal() or len(length) > 20:
                await problem(request, 400, "Invalid Content-Length")(scope, receive, send)
                return
            if int(length) > limit:
                await problem(request, 413, "Request body exceeds its size limit")(
                    scope, receive, send
                )
                return

        payload = bytearray()
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            chunk = message.get("body", b"")
            if len(payload) + len(chunk) > limit:
                await problem(request, 413, "Request body exceeds its size limit")(
                    scope, receive, send
                )
                return
            payload.extend(chunk)
            if not message.get("more_body", False):
                break

        replayed = False

        async def replay():
            nonlocal replayed
            if replayed:
                return await receive()
            replayed = True
            return {"type": "http.request", "body": bytes(payload), "more_body": False}

        await self.app(scope, replay, send)
