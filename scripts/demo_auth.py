from secrets import token_hex, token_urlsafe


def demo_account(client, *, name="Demo member", role="member", sessions=None):
    """Create an account on an isolated demo or test database, then obtain a session."""
    data = {"email": f"demo-{token_hex(8)}@example.com", "password": token_urlsafe(24)}
    account = client.post("/auth/register", json={"name": name, **data}).raise_for_status().json()
    if role != "member":
        from app.models import User

        with sessions.begin() as db:
            db.get(User, account["id"]).role = role
        account["role"] = role
    tokens = client.post("/auth/login", json=data).raise_for_status().json()
    return account, tokens


def sign_in_demo(client, **options) -> None:
    _, tokens = demo_account(client, **options)
    client.headers["Authorization"] = f"Bearer {tokens['access_token']}"
