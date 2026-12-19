import re
from hashlib import sha256
from secrets import token_urlsafe
from time import time
from uuid import UUID, uuid4

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import HTTPException
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, undefer

from app.auth_schemas import LoginRequest, RegisterRequest, TokenPair
from app.config import Settings
from app.models import AuthSession, User

ISSUER = "tasktracker"
AUDIENCE = "tasktracker-api"
ALGORITHM = "HS256"
DEV_KEY = token_urlsafe(48)
PASSWORDS = PasswordHasher(time_cost=2, memory_cost=19456, parallelism=1)
DUMMY_HASH = PASSWORDS.hash(token_urlsafe(32))


def invalid_credentials(detail: str = "Invalid or inactive credentials") -> HTTPException:
    return HTTPException(401, detail, headers={"WWW-Authenticate": "Bearer"})


def digest(token: str) -> str:
    return sha256(token.encode("ascii")).hexdigest()


class AuthTokens:
    def __init__(self, config: Settings):
        self._secret = config.jwt_secret.get_secret_value() if config.jwt_secret else DEV_KEY
        self.access_seconds = config.access_token_minutes * 60
        self.refresh_seconds = config.refresh_token_days * 86400

    def pair(
        self, session_id: str, user_id: int, session_expiry: int, refresh: str, now: int
    ) -> TokenPair:
        expiry = min(now + self.access_seconds, session_expiry)
        access = jwt.encode(
            {
                "iss": ISSUER,
                "aud": AUDIENCE,
                "sub": str(user_id),
                "sid": session_id,
                "jti": uuid4().hex,
                "iat": now,
                "exp": expiry,
                "token_use": "access",
            },
            self._secret,
            algorithm=ALGORITHM,
        )
        return TokenPair(access_token=access, refresh_token=refresh, expires_in=expiry - now)

    def claims(self, token: str) -> tuple[str, int] | None:
        if len(token) > 2048:
            return None
        try:
            payload = jwt.decode(
                token,
                self._secret,
                algorithms=[ALGORITHM],
                issuer=ISSUER,
                audience=AUDIENCE,
                options={"require": ["exp", "iat", "sub", "sid", "jti", "token_use", "iss", "aud"]},
            )
            if payload["token_use"] != "access":
                return None
            user_id = int(payload["sub"])
            if not 0 < user_id < 2**63:
                return None
            return str(UUID(payload["sid"])), user_id
        except (jwt.InvalidTokenError, ValueError, TypeError, AttributeError):
            return None


class AuthService:
    def __init__(self, db: Session, tokens: AuthTokens):
        self.db = db
        self.tokens = tokens

    def register(self, data: RegisterRequest) -> User:
        email = data.email.casefold()
        if self.db.scalar(select(User.id).where(func.lower(User.email) == email)) is not None:
            raise HTTPException(409, "Email already registered")
        user = User(
            name=data.name,
            email=email,
            role="member",
            password_hash=PASSWORDS.hash(data.password.get_secret_value()),
        )
        self.db.add(user)
        try:
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            raise HTTPException(409, "Email already registered") from exc
        return user

    def login(self, data: LoginRequest) -> TokenPair:
        query = (
            select(User)
            .options(undefer(User.password_hash))
            .where(User.email == data.email.casefold())
        )
        user = self.db.scalar(query)
        encoded = user.password_hash if user is not None and user.password_hash else DUMMY_HASH
        try:
            PASSWORDS.verify(encoded, data.password.get_secret_value())
        except (VerificationError, InvalidHashError) as exc:
            raise invalid_credentials("Invalid email or password") from exc
        if user is None or user.password_hash is None:
            raise invalid_credentials("Invalid email or password")
        if PASSWORDS.check_needs_rehash(encoded):
            user.password_hash = PASSWORDS.hash(data.password.get_secret_value())
        return self.issue_session(user.id)

    def issue_session(self, user_id: int) -> TokenPair:
        now = int(time())
        refresh = token_urlsafe(48)
        session = AuthSession(
            id=str(uuid4()),
            user_id=user_id,
            refresh_hash=digest(refresh),
            created_at=now,
            expires_at=now + self.tokens.refresh_seconds,
        )
        self.db.add(session)
        pair = self.tokens.pair(session.id, session.user_id, session.expires_at, refresh, now)
        self.db.commit()
        return pair

    def refresh(self, previous: str) -> TokenPair:
        if re.fullmatch(r"[A-Za-z0-9_-]{64}", previous) is None:
            raise invalid_credentials()
        now = int(time())
        new = token_urlsafe(48)
        query = (
            update(AuthSession)
            .where(
                AuthSession.refresh_hash == digest(previous),
                AuthSession.revoked_at.is_(None),
                AuthSession.expires_at > now,
            )
            .values(refresh_hash=digest(new))
            .returning(AuthSession.id, AuthSession.user_id, AuthSession.expires_at)
        )
        row = self.db.execute(query).one_or_none()
        if row is None:
            self.db.rollback()
            raise invalid_credentials()
        pair = self.tokens.pair(row.id, row.user_id, row.expires_at, new, now)
        self.db.commit()
        return pair

    def logout(self, session_id: str) -> None:
        self.db.execute(
            update(AuthSession)
            .where(AuthSession.id == session_id, AuthSession.revoked_at.is_(None))
            .values(revoked_at=int(time()))
        )
        self.db.commit()
