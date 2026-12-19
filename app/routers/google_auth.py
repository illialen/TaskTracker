from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session

from app.auth_schemas import TokenPair
from app.database import get_db
from app.errors import problem_responses
from app.services.auth import AuthService
from app.services.google_oauth import STATE_SECONDS, TICKET_SECONDS, GoogleOAuth, consume_ticket

router = APIRouter(prefix="/auth/google", tags=["Google OAuth"])
STATIC = Path(__file__).resolve().parents[1] / "static"
COOKIE_PATH = "/auth/google"
STATE_COOKIE = "tasktracker_google_state"
TICKET_COOKIE = "tasktracker_google_ticket"


def google(request: Request) -> GoogleOAuth:
    service = request.app.state.google_oauth
    if not service.enabled:
        raise HTTPException(503, "Google sign-in is not configured")
    return service


Provider = Annotated[GoogleOAuth, Depends(google)]
Db = Annotated[Session, Depends(get_db)]


def set_cookie(
    response: Response, key: str, value: str, seconds: int, provider: GoogleOAuth
) -> None:
    response.set_cookie(
        key,
        value,
        max_age=seconds,
        path=COOKIE_PATH,
        secure=provider.secure,
        httponly=True,
        samesite="lax",
    )


@router.get("/status")
def status(request: Request) -> dict[str, bool]:
    """Report whether Google sign-in is configured without exposing configuration values."""
    return {"google_configured": request.app.state.google_oauth.enabled}


@router.get(
    "/start", response_class=RedirectResponse, status_code=303, responses=problem_responses(503)
)
def start(provider: Provider, db: Db):
    """Create a browser-bound OAuth attempt and redirect to Google."""
    url, browser = provider.start(db)
    response = RedirectResponse(url, status_code=303)
    set_cookie(response, STATE_COOKIE, browser, STATE_SECONDS, provider)
    return response


@router.get(
    "/callback",
    response_class=RedirectResponse,
    status_code=303,
    responses=problem_responses(400, 401, 409, 422, 502, 503),
)
def callback(
    request: Request,
    provider: Provider,
    db: Db,
    state: Annotated[str, Query(max_length=128)] = "",
    code: Annotated[str | None, Query(max_length=2048)] = None,
    error: Annotated[str | None, Query(max_length=256)] = None,
):
    """Validate the one-use OAuth attempt and exchange the authorization code with Google."""
    ticket = provider.callback(
        db, state, request.cookies.get(STATE_COOKIE, ""), None if error else code
    )
    response = RedirectResponse("/auth/google/complete", status_code=303)
    set_cookie(response, TICKET_COOKIE, ticket, TICKET_SECONDS, provider)
    response.delete_cookie(STATE_COOKIE, path=COOKIE_PATH, secure=provider.secure, httponly=True)
    return response


@router.get("/complete", response_class=HTMLResponse, include_in_schema=False)
def complete(provider: Provider):
    return FileResponse(STATIC / "google_finish.html", media_type="text/html")


@router.get("/complete.js", include_in_schema=False)
def complete_script():
    return FileResponse(STATIC / "google_finish.js", media_type="text/javascript")


@router.post("/exchange", response_model=TokenPair, responses=problem_responses(401, 403, 503))
def exchange(request: Request, response: Response, provider: Provider, db: Db):
    """Use a short-lived sign-in ticket once, from the configured same-origin page."""
    if (
        request.headers.get("origin") != provider.origin
        or request.headers.get("x-oauth-exchange") != "1"
    ):
        raise HTTPException(403, "Use the same-origin Google sign-in page")
    user_id = consume_ticket(db, request.cookies.get(TICKET_COOKIE, ""))
    pair = AuthService(db, request.app.state.auth_tokens).issue_session(user_id)
    response.delete_cookie(TICKET_COOKIE, path=COOKIE_PATH, secure=provider.secure, httponly=True)
    return pair
