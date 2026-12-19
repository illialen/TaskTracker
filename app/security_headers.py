from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

BASE_CSP = "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
DOCS_CSP = (
    "default-src 'none'; script-src 'self' https://cdn.jsdelivr.net 'unsafe-inline'; "
    "style-src 'self' https://cdn.jsdelivr.net https://fonts.googleapis.com 'unsafe-inline'; "
    "font-src https://fonts.gstatic.com; img-src 'self' https: data:; connect-src 'self'; "
    "worker-src 'self' blob:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
)
DEMO_CSP = BASE_CSP + "; style-src 'unsafe-inline'"


class SecurityHeaders:
    def __init__(self, app: ASGIApp, *, https_only: bool):
        self.app = app
        self.https_only = https_only

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers["X-Content-Type-Options"] = "nosniff"
                headers["X-Frame-Options"] = "DENY"
                headers["Referrer-Policy"] = "no-referrer"
                headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
                path = scope["path"]
                if path in {"/docs", "/docs/oauth2-redirect", "/redoc"}:
                    csp = DOCS_CSP
                elif path.startswith("/demo/"):
                    csp = DEMO_CSP
                elif path == "/auth/google/complete":
                    csp = BASE_CSP + "; script-src 'self'; connect-src 'self'"
                else:
                    csp = BASE_CSP
                headers["Content-Security-Policy"] = csp
                if path.startswith("/auth/google/"):
                    headers["Cache-Control"] = "no-store"
                if self.https_only and scope.get("scheme") == "https":
                    headers["Strict-Transport-Security"] = "max-age=31536000"
            await send(message)

        await self.app(scope, receive, send_with_headers)
