from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from secrets import token_urlsafe
from time import time
from uuid import uuid4

import jwt
import pytest
from alembic import command
from alembic.config import Config
from pydantic import SecretStr, ValidationError
from sqlalchemy import select

from app.config import Settings
from app.models import AuthSession, User
from app.services.auth import AUDIENCE, ISSUER, AuthTokens

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def signup():
    return {"email": "student@example.com", "password": token_urlsafe(24), "name": "Student"}


def register(client, data):
    return client.post("/auth/register", json=data)


def login(client, data):
    return client.post("/auth/login", json={key: data[key] for key in ("email", "password")})


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


def assert_unauthorized(response):
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
    assert response.headers["content-type"] == "application/problem+json"


def test_register_uses_argon2id_and_normalized_unique_email(anonymous_client, signup, db):
    response = register(anonymous_client, {**signup, "email": "Student@EXAMPLE.COM"})
    assert response.status_code == 201
    assert response.json() == {
        "id": response.json()["id"],
        "email": signup["email"],
        "name": signup["name"],
        "role": "member",
    }
    with db() as session:
        user = session.scalar(select(User).where(User.email == signup["email"]))
        assert user.password_hash.startswith("$argon2id$")
        assert signup["password"] not in user.password_hash
    assert register(anonymous_client, signup).status_code == 409
    assert register(anonymous_client, {**signup, "role": "admin"}).status_code == 422


def test_protected_routes_and_openapi(anonymous_client):
    for path in (
        "/auth/me",
        "/projects",
        "/tasks",
        "/users",
        "/tasks/1/attachments",
        "/reports/" + str(uuid4()),
    ):
        assert_unauthorized(anonymous_client.get(path))
    assert anonymous_client.get("/health").status_code == 200
    spec = anonymous_client.get("/openapi.json").json()
    assert spec["components"]["securitySchemes"]["BearerAuth"]["bearerFormat"] == "JWT"
    assert spec["paths"]["/tasks"]["get"]["security"] == [{"BearerAuth": []}]


def test_login_failures_are_generic(anonymous_client, signup):
    assert register(anonymous_client, signup).status_code == 201
    wrong = login(anonymous_client, {**signup, "password": token_urlsafe(24)})
    missing = login(anonymous_client, {**signup, "email": "missing@example.com"})
    for response in (wrong, missing):
        assert_unauthorized(response)
    assert wrong.json() == missing.json()


def test_refresh_rotates_and_logout_revokes_all_tokens_in_session(anonymous_client, signup, db):
    assert register(anonymous_client, signup).status_code == 201
    response = login(anonymous_client, signup)
    assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
    original = response.json()
    assert original["access_token"].count(".") == 2
    with db() as session:
        stored = session.scalar(select(AuthSession))
        assert stored.refresh_hash == sha256(original["refresh_token"].encode()).hexdigest()
        assert stored.revoked_at is None
    assert (
        anonymous_client.get("/auth/me", headers=bearer(original["access_token"])).status_code
        == 200
    )
    assert_unauthorized(anonymous_client.get("/auth/me", headers=bearer(original["refresh_token"])))

    refreshed = anonymous_client.post(
        "/auth/refresh", json={"refresh_token": original["refresh_token"]}
    )
    assert refreshed.status_code == 200 and refreshed.headers["cache-control"] == "no-store"
    replacement = refreshed.json()
    assert replacement["access_token"] != original["access_token"]
    assert replacement["refresh_token"] != original["refresh_token"]
    assert_unauthorized(
        anonymous_client.post("/auth/refresh", json={"refresh_token": original["refresh_token"]})
    )
    with db() as session:
        stored = session.scalar(select(AuthSession))
        assert stored.refresh_hash == sha256(replacement["refresh_token"].encode()).hexdigest()
    assert (
        anonymous_client.get("/tasks", headers=bearer(replacement["access_token"])).status_code
        == 200
    )
    out = anonymous_client.post("/auth/logout", headers=bearer(replacement["access_token"]))
    assert out.status_code == 204 and not out.content
    with db() as session:
        assert session.scalar(select(AuthSession)).revoked_at is not None
    for token in (original["access_token"], replacement["access_token"]):
        assert_unauthorized(anonymous_client.get("/auth/me", headers=bearer(token)))
    assert_unauthorized(
        anonymous_client.post("/auth/refresh", json={"refresh_token": replacement["refresh_token"]})
    )


def test_logout_preserves_another_session(anonymous_client, signup):
    register(anonymous_client, signup).raise_for_status()
    first = login(anonymous_client, signup).raise_for_status().json()
    second = login(anonymous_client, signup).raise_for_status().json()
    assert (
        anonymous_client.post("/auth/logout", headers=bearer(first["access_token"])).status_code
        == 204
    )
    assert (
        anonymous_client.get("/auth/me", headers=bearer(second["access_token"])).status_code == 200
    )


def test_only_one_concurrent_refresh_succeeds(anonymous_client, signup):
    register(anonymous_client, signup).raise_for_status()
    original = login(anonymous_client, signup).raise_for_status().json()

    def refresh():
        return anonymous_client.post(
            "/auth/refresh", json={"refresh_token": original["refresh_token"]}
        ).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = [pool.submit(refresh) for _ in range(2)]
        assert sorted(future.result() for future in outcomes) == [200, 401]


@pytest.mark.parametrize("kind", ["expired", "wrong-signature", "wrong-audience", "not-access"])
def test_jwt_validation(anonymous_client, signup, db, kind):
    key = token_urlsafe(48)
    anonymous_client.app.state.auth_tokens = AuthTokens(Settings(jwt_secret=SecretStr(key)))
    user_id = register(anonymous_client, signup).raise_for_status().json()["id"]
    login(anonymous_client, signup).raise_for_status()
    with db() as session:
        session_id = session.scalar(select(AuthSession.id))
    now = int(time())
    payload = {
        "iss": ISSUER,
        "aud": AUDIENCE,
        "sub": str(user_id),
        "sid": session_id,
        "jti": uuid4().hex,
        "iat": now - 60,
        "exp": now + 60,
        "token_use": "access",
    }
    if kind == "expired":
        payload["exp"] = now - 1
    elif kind == "wrong-signature":
        key = token_urlsafe(48)
    elif kind == "wrong-audience":
        payload["aud"] = "other-api"
    else:
        payload["token_use"] = "refresh"
    assert_unauthorized(
        anonymous_client.get(
            "/auth/me", headers=bearer(jwt.encode(payload, key, algorithm="HS256"))
        )
    )


def test_expired_session_blocks_refresh_and_access(anonymous_client, signup, db):
    register(anonymous_client, signup).raise_for_status()
    tokens = login(anonymous_client, signup).raise_for_status().json()
    with db.begin() as session:
        session.scalar(select(AuthSession)).expires_at = int(time()) - 1
    assert_unauthorized(anonymous_client.get("/auth/me", headers=bearer(tokens["access_token"])))
    assert_unauthorized(
        anonymous_client.post("/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    )


def test_prod_requires_explicit_strong_key():
    with pytest.raises(ValidationError, match="JWT_SECRET is required"):
        Settings(app_env="prod")
    weak_example = "short-test-only"
    with pytest.raises(ValidationError, match="at least 32 bytes") as error:
        Settings(app_env="prod", jwt_secret=weak_example)
    assert weak_example not in str(error.value)


def test_upgrade_preserves_legacy_user_and_role(anonymous_client, db, signup):
    config = Config(ROOT / "alembic.ini")
    config.set_main_option("script_location", str(ROOT / "migrations"))
    engine = db.kw["bind"]
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        command.downgrade(config, "0002")
        connection.exec_driver_sql(
            "INSERT INTO users (name, email, role) VALUES ('Legacy','legacy@example.com','project_manager')"
        )
        command.upgrade(config, "head")
    with db() as session:
        user = session.scalar(select(User).where(User.email == "legacy@example.com"))
        assert user.role == "project_manager" and user.password_hash is None
    assert_unauthorized(login(anonymous_client, {**signup, "email": "legacy@example.com"}))
