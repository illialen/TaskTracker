from secrets import token_hex, token_urlsafe


def sign_in_demo(client) -> None:
    """Create a disposable account on a demo or test database and authorize the client."""
    data = {"email": f"demo-{token_hex(8)}@example.com", "password": token_urlsafe(24)}
    client.post("/auth/register", json={"name": "Demo member", **data}).raise_for_status()
    tokens = client.post("/auth/login", json=data).raise_for_status().json()
    client.headers["Authorization"] = f"Bearer {tokens['access_token']}"
