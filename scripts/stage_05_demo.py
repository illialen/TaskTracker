"""Serve a recording page containing real JWT-flow HTTP results with credentials redacted."""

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

import httpx
import uvicorn
from alembic import command
from alembic.config import Config
from starlette.staticfiles import StaticFiles

HOST = "127.0.0.1"
PORT = 8005
URL = f"http://{HOST}:{PORT}"
ROOT = Path(__file__).resolve().parents[1]


def collect(client: httpx.Client) -> list[dict]:
    steps = []

    def record(label, response, expected, *, tokens=False):
        if response.status_code != expected:
            raise RuntimeError(f"{label}: expected HTTP {expected}, got {response.status_code}")
        payload = response.json() if response.content else None
        if tokens:
            visible = {
                "access_token": "[приховано]",
                "refresh_token": "[приховано]",
                "token_type": payload["token_type"],
                "expires_in": payload["expires_in"],
            }
        else:
            visible = payload
        steps.append(
            {
                "title": label,
                "method": response.request.method,
                "path": response.request.url.path,
                "status": response.status_code,
                "response": visible,
            }
        )
        return payload

    credentials = {"email": "stage05-demo@example.com", "password": token_urlsafe(24)}
    record("Доступ до профілю без токена", client.get("/auth/me"), 401)
    record(
        "Реєстрація демонстраційного користувача",
        client.post("/auth/register", json={"name": "Demo JWT", **credentials}),
        201,
    )
    initial = record(
        "Вхід та перша пара токенів",
        client.post("/auth/login", json=credentials),
        200,
        tokens=True,
    )

    def headers(pair):
        return {"Authorization": f"Bearer {pair['access_token']}"}

    record("Профіль з access JWT", client.get("/auth/me", headers=headers(initial)), 200)
    record("Доступ до захищених задач", client.get("/tasks", headers=headers(initial)), 200)
    refreshed = record(
        "Оновлення JWT та ротація refresh-токена",
        client.post("/auth/refresh", json={"refresh_token": initial["refresh_token"]}),
        200,
        tokens=True,
    )
    if any(refreshed[key] == initial[key] for key in ("access_token", "refresh_token")):
        raise RuntimeError("The token pair did not rotate")
    record(
        "Попередній refresh-токен після ротації",
        client.post("/auth/refresh", json={"refresh_token": initial["refresh_token"]}),
        401,
    )
    record(
        "Вихід і відкликання сеансу", client.post("/auth/logout", headers=headers(refreshed)), 204
    )
    record("Доступ із відкликаним JWT", client.get("/auth/me", headers=headers(refreshed)), 401)
    record(
        "Оновлення токена після виходу",
        client.post("/auth/refresh", json={"refresh_token": refreshed["refresh_token"]}),
        401,
    )
    return steps


def write_page(directory: Path, evidence: dict) -> None:
    html_steps = []
    for index, step in enumerate(evidence["steps"], start=1):
        data = step["response"]
        response = (
            json.dumps(data, ensure_ascii=False, indent=2)
            if data is not None
            else "Порожнє тіло відповіді"
        )
        html_steps.append(
            f'<section id="step-{index}"><h2>{escape(step["title"])} '
            f"<span>HTTP {step['status']}</span></h2>"
            f"<p><code>{escape(step['method'])} {escape(step['path'])}</code></p>"
            f"<pre>{escape(response)}</pre></section>"
        )
    pr_url = escape(
        os.getenv(
            "TASKTRACKER_STAGE05_PR", "https://github.com/illialen/TaskTracker/tree/stage-05"
        ),
        quote=True,
    )
    page = f"""<!doctype html>
<html lang="uk"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>TaskTracker · Демонстрація етапу 5</title><style>
*{{box-sizing:border-box}}html{{scroll-padding-top:72px}}body{{margin:0;background:#f2f5f8;
color:#172a40;font:17px/1.5 system-ui,sans-serif}}main,nav>div{{max-width:980px;margin:auto;
padding:12px 20px}}nav{{position:sticky;top:0;background:#e8eff7;border-bottom:1px solid #c6d6e5}}
nav>div{{display:flex;gap:8px 22px;flex-wrap:wrap}}a{{color:#165184;text-underline-offset:3px}}
h1{{font-size:clamp(28px,5vw,47px);line-height:1.13;margin-bottom:8px}}h2{{margin:0;font-size:23px}}
p{{margin:8px 0}}section{{background:#fff;border:1px solid #d5dfe9;border-radius:12px;
padding:16px 20px;margin:12px 0}}span{{padding:3px 7px;background:#dcedf7;border-radius:6px;
font-size:15px;white-space:nowrap}}pre{{white-space:pre-wrap;overflow-wrap:anywhere;background:#eef3f8;
padding:12px;border-radius:6px;margin:8px 0;font:15px/1.4 Consolas,monospace}}
</style><nav><div><a href="/docs">Swagger</a><a href="#step-1">Вхід</a>
<a href="#step-6">Оновлення</a><a href="#step-8">Вихід</a><a href="#tests">Тести</a>
<a href="{pr_url}">GitHub</a></div></nav>
<main><h1>TaskTracker · Етап 5</h1>
<p>JWT-автентифікація. Тут збережено фактичні відповіді сервера з тимчасової бази.
Значення токенів і пароль приховано для відеозапису.</p>
<p>У <a href="/docs">Swagger UI</a> кнопка <strong>Authorize</strong> приймає access JWT як Bearer.</p>
{"".join(html_steps)}
<section id="tests"><h2>Інтеграційні тести</h2><pre>{escape(evidence["tests"])}</pre>
<p><a href="/demo/evidence.json">Відповіді цього запуску в JSON</a></p></section></main></html>"""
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
    )
    from app.database import engine
    from app.main import app
    from app.seed import main as seed

    page_directory = directory / "page"
    page_directory.mkdir()
    config = Config(ROOT / "alembic.ini")
    command.upgrade(config, "head")
    command.check(config)
    seed()
    tests = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "--disable-warnings"],
        cwd=ROOT,
        capture_output=True,
        check=True,
        text=True,
        encoding="utf-8",
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
    ).stdout.strip()
    app.mount("/demo", StaticFiles(directory=page_directory, html=True))
    server = uvicorn.Server(uvicorn.Config(app, host=HOST, port=PORT, log_level="warning"))
    worker = Thread(target=server.run, daemon=True)
    worker.start()
    try:
        deadline = monotonic() + 10
        while worker.is_alive() and not server.started and monotonic() < deadline:
            sleep(0.05)
        if not server.started:
            raise RuntimeError(f"Uvicorn could not start on {URL}")
        with httpx.Client(base_url=URL, timeout=10, trust_env=False) as client:
            client.get("/docs").raise_for_status()
            spec = client.get("/openapi.json").raise_for_status().json()
            if spec["components"]["securitySchemes"]["BearerAuth"]["scheme"] != "bearer":
                raise RuntimeError("Bearer authorization is missing from OpenAPI")
            write_page(page_directory, {"steps": collect(client), "tests": tests})
            client.get("/demo/").raise_for_status()
        print(f"Demo ready: {URL}/demo/\n{tests}", flush=True)
        worker.join()
    finally:
        server.should_exit = True
        worker.join(timeout=10)
        engine.dispose()


if __name__ == "__main__":
    try:
        with TemporaryDirectory(prefix="tasktracker-stage05-") as workdir:
            run_demo(Path(workdir))
    except KeyboardInterrupt:
        pass
