import re
from base64 import urlsafe_b64encode
from hashlib import sha256
from secrets import compare_digest, token_urlsafe
from time import time
from urllib.parse import urlencode, urlsplit

import httpx
import jwt
from fastapi import HTTPException
from pydantic import EmailStr, TypeAdapter
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import Settings
from app.models import OAuthAttempt, OAuthIdentity, OAuthTicket, User
from app.services.auth import digest

GOOGLE_ISSUER = "https://accounts.google.com"
AUTHORIZE_URL = GOOGLE_ISSUER + "/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
JWKS_URL = "https://www.googleapis.com/oauth2/v3/certs"
STATE_SECONDS = 300
TICKET_SECONDS = 60
opaque = re.compile(r"[A-Za-z0-9_-]{43}")
email_parser = TypeAdapter(EmailStr)


class GoogleOAuth:
    def __init__(self, config: Settings, *, transport: httpx.BaseTransport | None = None):
        self.client_id = config.google_client_id
        self.secret = config.google_client_secret
        self.redirect_uri = config.google_redirect_uri
        redirect = urlsplit(self.redirect_uri or "")
        self.origin = f"{redirect.scheme}://{redirect.netloc}"
        self.secure = redirect.scheme == "https"
        self.transport = transport

    @property
    def enabled(self) -> bool:
        return bool(self.client_id and self.secret and self.redirect_uri)

    def start(self, db: Session) -> tuple[str, str]:
        state = token_urlsafe(32)
        browser = token_urlsafe(32)
        verifier = token_urlsafe(48)
        nonce = token_urlsafe(32)
        now = int(time())
        db.execute(delete(OAuthAttempt).where(OAuthAttempt.expires_at <= now))
        db.add(
            OAuthAttempt(
                state_hash=digest(state),
                browser_hash=digest(browser),
                nonce=nonce,
                verifier=verifier,
                expires_at=now + STATE_SECONDS,
            )
        )
        db.commit()
        challenge = (
            urlsafe_b64encode(sha256(verifier.encode("ascii")).digest()).rstrip(b"=").decode()
        )
        query = urlencode(
            {
                "response_type": "code",
                "client_id": self.client_id,
                "redirect_uri": self.redirect_uri,
                "scope": "openid email profile",
                "state": state,
                "nonce": nonce,
                "code_challenge": challenge,
                "code_challenge_method": "S256",
            }
        )
        return f"{AUTHORIZE_URL}?{query}", browser

    def callback(self, db: Session, state: str, browser: str, code: str | None) -> str:
        if not opaque.fullmatch(state) or not opaque.fullmatch(browser):
            raise HTTPException(400, "Invalid or expired OAuth state")
        query = (
            delete(OAuthAttempt)
            .where(
                OAuthAttempt.state_hash == digest(state),
                OAuthAttempt.browser_hash == digest(browser),
                OAuthAttempt.expires_at > int(time()),
            )
            .returning(OAuthAttempt.nonce, OAuthAttempt.verifier)
        )
        attempt = db.execute(query).one_or_none()
        db.commit()
        if attempt is None:
            raise HTTPException(400, "Invalid or expired OAuth state")
        if not code:
            raise HTTPException(400, "Google sign-in was not completed")
        claims = self._verified_claims(code, attempt.nonce, attempt.verifier)
        return self._create_ticket(db, claims)

    def _verified_claims(self, code: str, nonce: str, verifier: str) -> dict:
        try:
            with httpx.Client(timeout=8, transport=self.transport) as client:
                token = client.post(
                    TOKEN_URL,
                    data={
                        "grant_type": "authorization_code",
                        "code": code,
                        "client_id": self.client_id,
                        "client_secret": self.secret.get_secret_value(),
                        "redirect_uri": self.redirect_uri,
                        "code_verifier": verifier,
                    },
                )
                if token.status_code in {400, 401}:
                    raise HTTPException(400, "Google declined the authorization code")
                token.raise_for_status()
                keys = client.get(JWKS_URL).raise_for_status().json()["keys"]
                signed = token.json()["id_token"]
            kid = jwt.get_unverified_header(signed).get("kid")
            jwk = next(
                key for key in keys if kid and key.get("kid") == kid and key.get("kty") == "RSA"
            )
            claims = jwt.decode(
                signed,
                jwt.PyJWK.from_dict(jwk, algorithm="RS256").key,
                algorithms=["RS256"],
                issuer=[GOOGLE_ISSUER, "accounts.google.com"],
                audience=self.client_id,
                options={
                    "strict_aud": True,
                    "require": ["iss", "aud", "exp", "iat", "sub", "nonce"],
                },
            )
            proof = claims["nonce"]
            if not isinstance(proof, str) or not compare_digest(proof.encode(), nonce.encode()):
                raise HTTPException(401, "Google identity could not be verified")
            if claims.get("azp", self.client_id) != self.client_id:
                raise HTTPException(401, "Google identity could not be verified")
            if claims.get("email_verified") is not True:
                raise HTTPException(401, "Google did not verify this email address")
            claims["email"] = email_parser.validate_python(claims.get("email")).casefold()
            if not 0 < len(claims["sub"]) <= 255 or len(claims["email"]) > 255:
                raise HTTPException(401, "Google identity could not be verified")
            return claims
        except httpx.RequestError as exc:
            raise HTTPException(503, "Google sign-in is temporarily unavailable") from exc
        except httpx.HTTPStatusError as exc:
            raise HTTPException(502, "Google sign-in returned an unexpected response") from exc
        except (
            jwt.PyJWTError,
            ValueError,
            TypeError,
            KeyError,
            StopIteration,
            AttributeError,
        ) as exc:
            raise HTTPException(401, "Google identity could not be verified") from exc

    def _create_ticket(self, db: Session, claims: dict) -> str:
        if db.get_bind().dialect.name == "sqlite":
            db.connection().exec_driver_sql("BEGIN IMMEDIATE")
        identity = db.get(OAuthIdentity, (GOOGLE_ISSUER, claims["sub"]))
        try:
            if identity is None:
                if (
                    db.scalar(select(User.id).where(func.lower(User.email) == claims["email"]))
                    is not None
                ):
                    raise HTTPException(409, "This email belongs to an existing account")
                profile_name = claims.get("name")
                name = profile_name.strip()[:100] if isinstance(profile_name, str) else ""
                user = User(name=name or "Google user", email=claims["email"], role="member")
                db.add(user)
                db.flush()
                identity = OAuthIdentity(
                    issuer=GOOGLE_ISSUER, subject=claims["sub"], user_id=user.id
                )
                db.add(identity)
            now = int(time())
            ticket = token_urlsafe(32)
            db.execute(delete(OAuthTicket).where(OAuthTicket.expires_at <= now))
            db.add(
                OAuthTicket(
                    ticket_hash=digest(ticket),
                    user_id=identity.user_id,
                    expires_at=now + TICKET_SECONDS,
                )
            )
            db.commit()
            return ticket
        except IntegrityError as exc:
            db.rollback()
            raise HTTPException(
                409, "Google identity could not be linked to a new account"
            ) from exc


def consume_ticket(db: Session, ticket: str) -> int:
    if not opaque.fullmatch(ticket):
        raise HTTPException(401, "Invalid or expired sign-in ticket")
    query = (
        delete(OAuthTicket)
        .where(OAuthTicket.ticket_hash == digest(ticket), OAuthTicket.expires_at > int(time()))
        .returning(OAuthTicket.user_id)
    )
    user_id = db.scalar(query)
    if user_id is None:
        db.rollback()
        raise HTTPException(401, "Invalid or expired sign-in ticket")
    return user_id
