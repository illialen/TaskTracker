from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from app.auth_schemas import AccountRead, LoginRequest, RefreshRequest, RegisterRequest, TokenPair
from app.authentication import SignedInUser, require_session
from app.database import get_db
from app.errors import problem_responses
from app.services.auth import AuthService

router = APIRouter(prefix="/auth", tags=["Authentication"])


def get_auth_service(request: Request, db: Annotated[Session, Depends(get_db)]) -> AuthService:
    return AuthService(db, request.app.state.auth_tokens)


Service = Annotated[AuthService, Depends(get_auth_service)]
Principal = Annotated[SignedInUser, Depends(require_session)]


@router.post(
    "/register", status_code=201, response_model=AccountRead, responses=problem_responses(409, 422)
)
def register(payload: RegisterRequest, service: Service):
    """Create a member account. Password hashes are never returned by the API."""
    return service.register(payload)


def prevent_caching(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"
    response.headers["Pragma"] = "no-cache"


@router.post("/login", response_model=TokenPair, responses=problem_responses(401, 422))
def login(payload: LoginRequest, response: Response, service: Service):
    """Sign in with email and password to create a new session and token pair."""
    prevent_caching(response)
    return service.login(payload)


@router.post("/refresh", response_model=TokenPair, responses=problem_responses(401, 422))
def refresh(payload: RefreshRequest, response: Response, service: Service):
    """Rotate the refresh token and issue a new access token for the same session."""
    prevent_caching(response)
    return service.refresh(payload.refresh_token.get_secret_value())


@router.post("/logout", status_code=204, responses=problem_responses(401))
def logout(user: Principal, service: Service):
    """Revoke the current session, including previously issued access and refresh tokens."""
    service.logout(user.session_id)
    return Response(status_code=204)


@router.get("/me", response_model=AccountRead, responses=problem_responses(401))
def me(user: Principal):
    """Read the account attached to the authenticated session."""
    return user.account
