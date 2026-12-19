import json
from base64 import urlsafe_b64encode
from hashlib import sha256
from secrets import token_urlsafe
from time import time
from urllib.parse import parse_qs, urlsplit

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import select

from app.config import Settings, settings
from app.main import create_app
from app.models import OAuthAttempt, OAuthIdentity, OAuthTicket, User
from app.services.google_oauth import GOOGLE_ISSUER, JWKS_URL, TOKEN_URL, GoogleOAuth

CLIENT_ID = "test-client.example.com"
ORIGIN = "http://localhost:8007"
REDIRECT = ORIGIN + "/auth/google/callback"
ACCOUNT = "google-user@example.com"


@pytest.fixture(scope="module")
def signing_key():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key()))
    return key, {**public, "kid": "unit-test-key", "use": "sig"}


class GoogleFixture:
    def __init__(self, client, signing_key):
        self.client = client
        self.key, self.public = signing_key
        self.requests = []
        self.authorization = {}
        self.overrides = {}
        self.secret = token_urlsafe(24)
        config = Settings(
            google_client_id=CLIENT_ID,
            google_client_secret=self.secret,
            google_redirect_uri=REDIRECT,
        )
        client.app.state.google_oauth = GoogleOAuth(
            config, transport=httpx.MockTransport(self.respond)
        )

    def respond(self, request):
        self.requests.append(str(request.url))
        if str(request.url) == JWKS_URL:
            return httpx.Response(200, json={"keys": [self.public]})
        assert str(request.url) == TOKEN_URL
        form = parse_qs(request.content.decode())
        assert form["grant_type"] == ["authorization_code"]
        assert form["code"] == ["controlled-code"]
        assert form["client_secret"] == [self.secret]
        assert form["redirect_uri"] == [REDIRECT]
        verifier = form["code_verifier"][0]
        challenge = urlsafe_b64encode(sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        assert self.authorization["code_challenge"] == [challenge]
        now = int(time())
        claims = {
            "iss": GOOGLE_ISSUER,
            "aud": CLIENT_ID,
            "iat": now,
            "exp": now + 120,
            "sub": "unit-test-subject",
            "nonce": self.authorization["nonce"][0],
            "email": ACCOUNT,
            "email_verified": True,
            "name": "Google Test Person",
            **self.overrides,
        }
        identity = jwt.encode(
            claims, self.key, algorithm="RS256", headers={"kid": self.public["kid"]}
        )
        return httpx.Response(
            200, json={"id_token": identity, "access_token": "fixture-provider-token"}
        )

    def start(self):
        response = self.client.get("/auth/google/start", follow_redirects=False)
        assert response.status_code == 303
        target = urlsplit(response.headers["location"])
        assert (target.scheme, target.netloc, target.path) == (
            "https",
            "accounts.google.com",
            "/o/oauth2/v2/auth",
        )
        self.authorization = parse_qs(target.query)
        assert self.authorization["client_id"] == [CLIENT_ID]
        assert self.authorization["redirect_uri"] == [REDIRECT]
        assert self.authorization["response_type"] == ["code"]
        assert self.authorization["code_challenge_method"] == ["S256"]
        assert (
            "HttpOnly" in response.headers["set-cookie"]
            and "SameSite=lax" in response.headers["set-cookie"]
        )
        return self.authorization["state"][0]

    def callback(self, state, **extra):
        params = {"state": state, "code": "controlled-code", **extra}
        return self.client.get("/auth/google/callback", params=params, follow_redirects=False)


@pytest.fixture
def google_flow(anonymous_client, signing_key):
    return GoogleFixture(anonymous_client, signing_key)


def test_google_oauth_round_trip_and_one_use(google_flow, db):
    client = google_flow.client
    state = google_flow.start()
    result = google_flow.callback(state)
    assert result.status_code == 303 and result.headers["location"] == "/auth/google/complete"
    assert google_flow.requests == [TOKEN_URL, JWKS_URL]
    assert google_flow.callback(state).status_code == 400
    assert google_flow.requests == [TOKEN_URL, JWKS_URL]
    page = client.get(result.headers["location"])
    assert page.status_code == 200 and "fixture-provider-token" not in page.text
    assert "script-src 'self'" in page.headers["content-security-policy"]
    assert page.headers["cache-control"] == "no-store"
    exchanged = client.post(
        "/auth/google/exchange", headers={"Origin": ORIGIN, "X-OAuth-Exchange": "1"}
    )
    assert exchanged.status_code == 200
    assert "fixture-provider-token" not in exchanged.text
    tokens = exchanged.json()
    assert tokens["access_token"] and tokens["refresh_token"]
    assert (
        client.post(
            "/auth/google/exchange", headers={"Origin": ORIGIN, "X-OAuth-Exchange": "1"}
        ).status_code
        == 401
    )
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}
    profile = client.get("/auth/me", headers=headers)
    assert profile.status_code == 200 and profile.json()["role"] == "member"
    assert client.get("/tasks", headers=headers).status_code == 200
    with db() as session:
        identity = session.get(OAuthIdentity, (GOOGLE_ISSUER, "unit-test-subject"))
        user = session.get(User, identity.user_id)
        assert user.email == ACCOUNT and user.password_hash is None
        assert session.scalars(select(OAuthTicket)).all() == []
        assert session.scalars(select(OAuthAttempt)).all() == []


def test_callback_requires_browser_binding_and_consumes_denial(google_flow):
    state = google_flow.start()
    cookie = google_flow.client.cookies.get("tasktracker_google_state")
    google_flow.client.cookies.clear()
    assert google_flow.callback(state).status_code == 400
    google_flow.client.cookies.set("tasktracker_google_state", cookie)
    assert google_flow.callback(state, error="access_denied").status_code == 400
    assert google_flow.callback(state).status_code == 400
    assert google_flow.requests == []


@pytest.mark.parametrize(
    "changes",
    [
        {"email_verified": False},
        {"nonce": "different"},
        {"aud": "wrong-client"},
        {"iss": "https://different.example.com"},
        {"azp": "wrong-client"},
        {"exp": 1},
    ],
)
def test_google_rejects_unverified_identity(google_flow, changes, db):
    google_flow.overrides.update(changes)
    assert google_flow.callback(google_flow.start()).status_code == 401
    with db() as session:
        assert session.scalars(select(OAuthIdentity)).all() == []


def test_google_verified_email_does_not_link_existing_account(google_flow, db):
    client = google_flow.client
    response = client.post(
        "/auth/register", json={"name": "Local", "email": ACCOUNT, "password": token_urlsafe(24)}
    )
    assert response.status_code == 201
    assert google_flow.callback(google_flow.start()).status_code == 409
    with db() as session:
        found = session.scalar(select(User).where(User.email == ACCOUNT))
        assert found.name == "Local" and found.password_hash.startswith("$argon2id$")
        assert session.scalars(select(OAuthIdentity)).all() == []


def test_exchange_rejects_cross_origin_and_allows_correct_origin(google_flow):
    client = google_flow.client
    assert google_flow.callback(google_flow.start()).status_code == 303
    path = "/auth/google/exchange"
    assert (
        client.post(
            path, headers={"Origin": "https://outside.example.com", "X-OAuth-Exchange": "1"}
        ).status_code
        == 403
    )
    assert client.post(path, headers={"Origin": ORIGIN}).status_code == 403
    assert client.post(path, headers={"Origin": ORIGIN, "X-OAuth-Exchange": "1"}).status_code == 200


def test_google_returning_subject_keeps_same_local_account(google_flow, db):
    assert google_flow.callback(google_flow.start()).status_code == 303
    assert google_flow.callback(google_flow.start()).status_code == 303
    with db() as session:
        assert len(session.scalars(select(OAuthIdentity)).all()) == 1
        assert len(session.scalars(select(User)).all()) == 1


def test_unconfigured_google_returns_clear_status(anonymous_client):
    anonymous_client.app.state.google_oauth = GoogleOAuth(Settings())
    assert anonymous_client.get("/auth/google/status").json() == {"google_configured": False}
    assert anonymous_client.get("/auth/google/start", follow_redirects=False).status_code == 503


def test_google_settings_require_all_values_and_safe_callback():
    with pytest.raises(ValidationError):
        Settings(google_client_id=CLIENT_ID)
    with pytest.raises(ValidationError):
        Settings(
            google_client_id=CLIENT_ID,
            google_client_secret=token_urlsafe(24),
            google_redirect_uri="http://outside.example.com/auth/google/callback",
        )


def test_body_limit_applies_with_and_without_content_length(monkeypatch):
    monkeypatch.setattr(settings, "max_request_bytes", 65536)
    with TestClient(create_app()) as client:
        oversized = b"x" * 65537
        for data in (oversized, iter((b"x" * 32768, b"x" * 32769))):
            request = client.build_request(
                "POST", "/auth/login", content=data, headers={"Content-Type": "application/json"}
            )
            result = client.send(request)
            assert result.status_code == 413
            assert result.headers["content-type"] == "application/problem+json"
        assert client.get("/health").status_code == 200


def test_production_errors_do_not_reveal_internal_details(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "app_env", "prod")
    monkeypatch.setattr(settings, "require_https", True)
    app = create_app()

    @app.get("/internal-test")
    def fail():
        raise RuntimeError("internal detail, private to server")

    with TestClient(app, base_url="https://testserver", raise_server_exceptions=False) as client:
        response = client.get("/internal-test")
    assert response.status_code == 500
    assert response.json()["detail"] == "An unexpected error occurred"
    assert "internal detail" not in response.text and "Traceback" not in response.text
