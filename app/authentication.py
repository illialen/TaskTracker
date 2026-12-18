from time import time
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from starlette.authentication import AuthCredentials, AuthenticationBackend, BaseUser
from starlette.concurrency import run_in_threadpool
from starlette.requests import HTTPConnection

from app.auth_schemas import AccountRead
from app.models import AuthSession, User
from app.services.auth import invalid_credentials

bearer = HTTPBearer(
    scheme_name="BearerAuth",
    bearerFormat="JWT",
    description="Paste only the access_token in Authorize.",
    auto_error=False,
)


class SignedInUser(BaseUser):
    def __init__(self, account: AccountRead, session_id: str):
        self.account = account
        self.session_id = session_id

    @property
    def is_authenticated(self) -> bool:
        return True

    @property
    def display_name(self) -> str:
        return self.account.name

    @property
    def identity(self) -> str:
        return str(self.account.id)


class JWTBackend(AuthenticationBackend):
    async def authenticate(self, conn: HTTPConnection):
        scheme, _, token = conn.headers.get("authorization", "").partition(" ")
        if scheme.lower() != "bearer" or not token:
            return None
        claims = conn.app.state.auth_tokens.claims(token)
        if claims is None:
            return None
        sessions = conn.app.state.auth_session_factory
        session_id, user_id = claims
        account = await run_in_threadpool(load_account, sessions, session_id, user_id)
        if account is None:
            return None
        return AuthCredentials(["authenticated"]), SignedInUser(account, session_id)


def load_account(sessions, session_id: str, user_id: int) -> AccountRead | None:
    with sessions() as db:
        query = (
            select(User)
            .join(AuthSession, AuthSession.user_id == User.id)
            .where(
                User.id == user_id,
                AuthSession.id == session_id,
                AuthSession.revoked_at.is_(None),
                AuthSession.expires_at > int(time()),
            )
        )
        user = db.scalar(query)
        return AccountRead.model_validate(user) if user is not None else None


def require_session(
    request: Request,
    _credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> SignedInUser:
    user = request.user
    if not isinstance(user, SignedInUser):
        raise invalid_credentials()
    return user
