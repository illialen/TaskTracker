"""Prepare the Stage 7 recording page using real local requests and Google discovery."""

import json
import os
import subprocess
import sys
from html import escape
from pathlib import Path
from secrets import token_urlsafe
from tempfile import TemporaryDirectory
from threading import Thread
from time import monotonic, sleep
from urllib.parse import parse_qs, urlsplit

import httpx
import uvicorn
from alembic import command
from alembic.config import Config
from starlette.staticfiles import StaticFiles

from scripts.demo_auth import demo_account

URL = "http://127.0.0.1:8007"
ROOT = Path(__file__).resolve().parents[1]
DISCOVERY = "https://accounts.google.com/.well-known/openid-configuration"


def discovery() -> dict:
    try:
        response = httpx.get(DISCOVERY, timeout=8).raise_for_status()
        metadata = response.json()
        return {
            "http": response.status_code,
            "issuer": metadata["issuer"],
            "authorization_endpoint": metadata["authorization_endpoint"],
            "token_endpoint": metadata["token_endpoint"],
        }
    except (httpx.HTTPError, ValueError, KeyError) as exc:
        return {"available": False, "result": type(exc).__name__}


def collect(client: httpx.Client, sessions, max_bytes: int) -> list[dict]:
    steps = []

    def record(label: str, response: httpx.Response, expected: int, data=None) -> None:
        if response.status_code != expected:
            raise RuntimeError(f"{label}: expected {expected}, got {response.status_code}")
        steps.append(
            {
                "title": label,
                "method": response.request.method,
                "path": response.request.url.path,
                "status": expected,
                "response": data if data is not None else response.json(),
            }
        )

    state = client.get("/auth/google/status")
    record("Стан Google OAuth", state, 200)
    start = client.get("/auth/google/start", follow_redirects=False)
    if state.json()["google_configured"]:
        target = urlsplit(start.headers["location"])
        hints = parse_qs(target.query)
        if target.hostname != "accounts.google.com" or hints.get("code_challenge_method") != [
            "S256"
        ]:
            raise RuntimeError("Unexpected Google authorization redirect")
        record(
            "Перенаправлення до Google",
            start,
            303,
            {
                "google": target.hostname,
                "authorization_code": hints.get("response_type") == ["code"],
                "pkce": "S256",
                "state_included": "state" in hints,
            },
        )
    else:
        record("Запуск OAuth без параметрів OAuth-клієнта", start, 503)
    record("Захищений профіль без входу", client.get("/auth/me"), 401)
    record(
        "Зайве поле role відхилено",
        client.post(
            "/auth/register",
            json={
                "name": "Demo",
                "email": "stage07-demo@example.com",
                "password": token_urlsafe(24),
                "role": "admin",
            },
        ),
        422,
    )
    record(
        "Перевищення загального ліміту HTTP",
        client.post(
            "/auth/login",
            content=b" " * (max_bytes + 1),
            headers={"Content-Type": "application/json"},
        ),
        413,
    )
    account, tokens = demo_account(
        client, name="Демо адміністратор", role="admin", sessions=sessions
    )
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}
    project = (
        client.post(
            "/projects",
            headers=headers,
            json={"name": "Перевірка файлів", "manager_id": account["id"]},
        )
        .raise_for_status()
        .json()
    )
    task = (
        client.post(
            "/tasks",
            headers=headers,
            json={"title": "Демонстраційна задача", "project_id": project["id"]},
        )
        .raise_for_status()
        .json()
    )
    record(
        "Файл перевищує 1 MiB",
        client.post(
            f"/tasks/{task['id']}/attachments",
            headers=headers,
            files={"file": ("large.txt", b"x" * (1024 * 1024 + 1), "text/plain")},
        ),
        413,
    )
    client.post("/auth/logout", headers=headers).raise_for_status()
    return steps


def write_page(directory: Path, evidence: dict) -> None:
    def show(data):
        return escape(json.dumps(data, ensure_ascii=False, indent=2))

    parts = [
        f"<section><h2>{escape(step['title'])} <span>HTTP {step['status']}</span></h2>"
        f"<p><code>{escape(step['method'])} {escape(step['path'])}</code></p>"
        f"<pre>{show(step['response'])}</pre></section>"
        for step in evidence["steps"]
    ]
    pr_url = escape(
        os.getenv(
            "TASKTRACKER_STAGE07_PR", "https://github.com/illialen/TaskTracker/tree/stage-07"
        ),
        quote=True,
    )
    configured = evidence["steps"][0]["response"]["google_configured"]
    note = (
        "OAuth-клієнт налаштовано. Для живого входу підтвердь акаунт на сторінці Google."
        if configured
        else "Живий вхід очікує налаштування OAuth-клієнта. Нижче показано фактичний стан і перевірки."
    )
    action = '<p><a href="/auth/google/start">Увійти через Google</a></p>' if configured else ""
    page = f"""<!doctype html>
<html lang="uk"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>TaskTracker · Демонстрація етапу 7</title><style>
*{{box-sizing:border-box}}html{{scroll-padding-top:72px}}body{{margin:0;background:#f2f5f8;
color:#172a40;font:17px/1.5 system-ui,sans-serif}}main,nav>div{{max-width:980px;margin:auto;
padding:12px 20px}}nav{{position:sticky;top:0;background:#e8eff7;border-bottom:1px solid #c6d6e5}}
nav>div{{display:flex;gap:8px 22px;flex-wrap:wrap}}a{{color:#165184;text-underline-offset:3px}}
h1{{font-size:clamp(28px,5vw,47px);line-height:1.13;margin-bottom:8px}}h2{{margin:0;font-size:23px}}
p{{margin:8px 0}}section{{background:#fff;border:1px solid #d5dfe9;border-radius:12px;
padding:16px 20px;margin:12px 0}}span{{padding:3px 7px;background:#dcedf7;border-radius:6px;
font-size:15px;white-space:nowrap}}pre{{white-space:pre-wrap;overflow-wrap:anywhere;background:#eef3f8;
padding:12px;border-radius:6px;margin:10px 0 0;font:15px/1.4 Consolas,monospace}}
</style><nav><div><a href="#google">Google OAuth</a><a href="#validation">Валідація</a>
<a href="#tests">Тести</a><a href="/docs">Swagger</a><a href="{pr_url}">GitHub</a></div></nav>
<main><h1>TaskTracker · Етап 7</h1><p>{note}</p>{action}
<section id="google"><h2>Публічна конфігурація Google OpenID Connect</h2>
<p>Запит до реального Google Discovery. Цей ресурс описує провайдера.</p>
<pre>{show(evidence["discovery"])}</pre></section>
{"".join(parts[:2])}
<div id="validation">{"".join(parts[2:])}</div>
<section id="tests"><h2>Інтеграційні тести</h2><p>Автоматичний OAuth-тест використовує тестовий транспорт.</p>
<pre>{escape(evidence["tests"])}</pre><p><a href="/demo/evidence.json">Результати цього запуску в JSON</a></p>
</section></main></html>"""
    (directory / "index.html").write_text(page, encoding="utf-8")
    (directory / "evidence.json").write_text(
        json.dumps(evidence, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def run_demo(directory: Path) -> None:
    os.environ.update(
        APP_ENV="dev",
        DATABASE_URL=f"sqlite:///{(directory / 'demo.db').as_posix()}",
        ATTACHMENT_DIR=str(directory / "uploads"),
        JWT_SECRET=token_urlsafe(48),
        REPORT_DEMO_DELAY_SECONDS="0",
        REQUIRE_HTTPS="false",
        MAX_REQUEST_BYTES="2097152",
    )
    from app.config import settings
    from app.database import SessionLocal, engine
    from app.main import app

    page_dir = directory / "page"
    page_dir.mkdir()
    config = Config(ROOT / "alembic.ini")
    command.upgrade(config, "head")
    command.check(config)
    test_env = {**os.environ, "PYTHONIOENCODING": "utf-8", "CORS_ORIGINS": "http://localhost:5173"}
    for variable in ("GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "GOOGLE_REDIRECT_URI"):
        test_env[variable] = ""
    tests = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "--disable-warnings"],
        cwd=ROOT,
        capture_output=True,
        check=True,
        text=True,
        encoding="utf-8",
        env=test_env,
    ).stdout.strip()
    app.mount("/demo", StaticFiles(directory=page_dir, html=True))
    server = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=8007, log_level="warning", access_log=False)
    )
    worker = Thread(target=server.run, daemon=True)
    worker.start()
    try:
        deadline = monotonic() + 10
        while worker.is_alive() and not server.started and monotonic() < deadline:
            sleep(0.05)
        if not server.started:
            raise RuntimeError(f"Uvicorn could not start on {URL}")
        with httpx.Client(base_url=URL, timeout=10, trust_env=False) as client:
            evidence = {
                "discovery": discovery(),
                "steps": collect(client, SessionLocal, settings.max_request_bytes),
                "tests": tests,
            }
            write_page(page_dir, evidence)
            client.get("/demo/").raise_for_status()
        print(f"Demo ready: {URL}/demo/\n{tests}", flush=True)
        worker.join()
    finally:
        server.should_exit = True
        worker.join(timeout=10)
        engine.dispose()


if __name__ == "__main__":
    try:
        with TemporaryDirectory(prefix="tasktracker-stage07-") as workdir:
            run_demo(Path(workdir))
    except KeyboardInterrupt:
        pass
