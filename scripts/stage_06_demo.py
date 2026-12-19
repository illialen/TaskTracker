"""Run real Stage 6 requests and open a recording page on a disposable local database."""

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

from scripts.demo_auth import demo_account

HOST = "127.0.0.1"
PORT = 8006
URL = f"http://{HOST}:{PORT}"
ROOT = Path(__file__).resolve().parents[1]


def collect(client: httpx.Client, sessions) -> list[dict]:
    steps = []

    def request(label, method, path, expected, *, token=None, body=None, headers=None, cors=False):
        headers = dict(headers or {})
        if token:
            headers["Authorization"] = f"Bearer {token}"
        response = client.request(method, path, json=body, headers=headers)
        if response.status_code != expected:
            raise RuntimeError(f"{label}: expected {expected}, got {response.status_code}")
        if cors:
            data = {
                "access-control-allow-origin": response.headers.get("access-control-allow-origin"),
                "access-control-allow-headers": response.headers.get(
                    "access-control-allow-headers"
                ),
                "access-control-allow-credentials": response.headers.get(
                    "access-control-allow-credentials"
                ),
            }
        elif path == "/health":
            data = {
                header: response.headers[header]
                for header in (
                    "x-content-type-options",
                    "x-frame-options",
                    "referrer-policy",
                    "content-security-policy",
                )
            }
        else:
            data = response.json() if response.content else None
        steps.append(
            {"title": label, "method": method, "path": path, "status": expected, "response": data}
        )
        return data

    request("Анонімний запит до проєктів", "GET", "/projects", 401)
    admin, admin_pair = demo_account(
        client, name="Демо адміністратор", role="admin", sessions=sessions
    )
    manager, manager_pair = demo_account(client, name="Демо менеджер")
    other, other_pair = demo_account(client, name="Інший менеджер")
    member, member_pair = demo_account(client, name="Демо учасник")
    admin_token, manager_token, other_token, member_token = (
        pair["access_token"] for pair in (admin_pair, manager_pair, other_pair, member_pair)
    )
    request(
        "Адміністратор призначає роль менеджера",
        "PATCH",
        f"/users/{manager['id']}/role",
        200,
        token=admin_token,
        body={"role": "project_manager"},
    )
    client.patch(
        f"/users/{other['id']}/role",
        json={"role": "project_manager"},
        headers={"Authorization": f"Bearer {admin_token}"},
    ).raise_for_status()
    own = (
        client.post(
            "/projects",
            json={"name": "Проєкт менеджера", "manager_id": manager["id"]},
            headers={"Authorization": f"Bearer {manager_token}"},
        )
        .raise_for_status()
        .json()
    )
    foreign = (
        client.post(
            "/projects",
            json={"name": "Інший проєкт", "manager_id": other["id"]},
            headers={"Authorization": f"Bearer {other_token}"},
        )
        .raise_for_status()
        .json()
    )
    request(
        "Менеджер читає власний проєкт", "GET", f"/projects/{own['id']}", 200, token=manager_token
    )
    request(
        "Менеджер запитує чужий проєкт",
        "GET",
        f"/projects/{foreign['id']}",
        403,
        token=manager_token,
    )
    request(
        "Адміністратор читає той самий проєкт",
        "GET",
        f"/projects/{foreign['id']}",
        200,
        token=admin_token,
    )
    request(
        "Учасник запитує зміну власної ролі",
        "PATCH",
        f"/users/{member['id']}/role",
        403,
        token=member_token,
        body={"role": "admin"},
    )
    task = (
        client.post(
            "/tasks",
            json={
                "title": "Підготувати звіт",
                "project_id": own["id"],
                "assignee_id": member["id"],
            },
            headers={"Authorization": f"Bearer {manager_token}"},
        )
        .raise_for_status()
        .json()
    )
    path = f"/tasks/{task['id']}"
    request(
        "Учасник змінює статус призначеної задачі",
        "PATCH",
        path + "/status",
        200,
        token=member_token,
        body={"status": "done"},
    )
    request(
        "Перевірка дозволених полів оновлення",
        "PATCH",
        path + "/status",
        422,
        token=member_token,
        body={"status": "todo", "assignee_id": admin["id"]},
    )
    request(
        "Учасник залишає текстовий коментар",
        "POST",
        path + "/comments",
        201,
        token=member_token,
        body={"text": "Перевірено <нотатка> та лапки «так»."},
    )
    preflight = {
        "Access-Control-Request-Method": "GET",
        "Access-Control-Request-Headers": "authorization",
    }
    request(
        "CORS для http://localhost:5173",
        "OPTIONS",
        "/tasks",
        200,
        headers={"Origin": "http://localhost:5173", **preflight},
        cors=True,
    )
    request(
        "CORS для стороннього origin",
        "OPTIONS",
        "/tasks",
        400,
        headers={"Origin": "https://outside.example.com", **preflight},
        cors=True,
    )
    request("Заголовки безпеки API", "GET", "/health", 200)
    return steps


def write_page(directory: Path, evidence: dict) -> None:
    sections = []
    for index, step in enumerate(evidence["steps"], start=1):
        data = escape(json.dumps(step["response"], ensure_ascii=False, indent=2))
        sections.append(
            f'<section id="step-{index}"><h2>{escape(step["title"])} <span>HTTP {step["status"]}</span></h2>'
            f"<p><code>{escape(step['method'])} {escape(step['path'])}</code></p><pre>{data}</pre></section>"
        )
    pr_url = escape(
        os.getenv(
            "TASKTRACKER_STAGE06_PR", "https://github.com/illialen/TaskTracker/tree/stage-06"
        ),
        quote=True,
    )
    tls = evidence.get("tls")
    tls_result = (
        f"<p>Окрема TLS-перевірка · <code>{escape(tls['result'])}</code></p>" if tls else ""
    )
    page = f"""<!doctype html>
<html lang="uk"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>TaskTracker · Демонстрація етапу 6</title>
<style>
*{{box-sizing:border-box}}html{{scroll-padding-top:72px}}body{{margin:0;background:#f2f5f8;
color:#172a40;font:17px/1.5 system-ui,sans-serif}}main,nav>div{{max-width:980px;margin:auto;
padding:12px 20px}}nav{{position:sticky;top:0;background:#e8eff7;border-bottom:1px solid #c6d6e5}}
nav>div{{display:flex;gap:8px 22px;flex-wrap:wrap}}a{{color:#165184;text-underline-offset:3px}}
h1{{font-size:clamp(28px,5vw,47px);line-height:1.13;margin-bottom:8px}}h2{{margin:0;font-size:23px}}
p{{margin:8px 0}}section{{background:#fff;border:1px solid #d5dfe9;border-radius:12px;
padding:16px 20px;margin:12px 0}}span{{padding:3px 7px;background:#dcedf7;border-radius:6px;
font-size:15px;white-space:nowrap}}pre{{white-space:pre-wrap;overflow-wrap:anywhere;background:#eef3f8;
padding:12px;border-radius:6px;margin:10px 0 0;font:15px/1.4 Consolas,monospace}}
th,td{{padding:7px 10px;text-align:left;border-bottom:1px solid #d5dfe9}}table{{border-collapse:collapse}}
</style><nav><div><a href="/docs">Swagger</a><a href="#roles">Ролі</a>
<a href="#step-1">Доступ</a><a href="#step-7">Задачі</a><a href="#step-10">CORS</a>
<a href="#tests">Тести</a><a href="{pr_url}">GitHub</a></div></nav>
<main><h1>TaskTracker · Етап 6</h1>
<p>Фактичні відповіді локального сервера з тимчасової SQLite. Облікові дані та токени приховано.</p>
<section id="roles"><h2>Права доступу</h2><table><thead><tr><th>Роль</th><th>Доступ і дії</th></tr></thead>
<tbody><tr><td>admin</td><td>Усі проєкти й задачі. Керування ролями.</td></tr>
<tr><td>project_manager</td><td>Власні проєкти й задачі в них. Призначення виконавців.</td></tr>
<tr><td>member</td><td>Призначені задачі. Зміна статусу, коментарі й вкладення доступної задачі.</td></tr></tbody></table></section>
{"".join(sections)}
<section id="https"><h2>HTTPS і CSRF</h2>
<p>У prod HTTP перенаправляється на HTTPS, а HTTPS-відповідь містить HSTS.</p>
{tls_result}
<p>Клієнт явно передає Bearer у заголовку Authorization. Сесійні cookies не використовуються.</p>
</section>
<section id="tests"><h2>Інтеграційні тести</h2><pre>{escape(evidence["tests"])}</pre>
<p><a href="/demo/evidence.json">Результати цього запуску в JSON</a></p></section>
</main></html>"""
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
        CORS_ORIGINS="http://localhost:5173",
        REQUIRE_HTTPS="false",
    )
    from app.database import SessionLocal, engine
    from app.main import app

    page_dir = directory / "page"
    page_dir.mkdir()
    config = Config(ROOT / "alembic.ini")
    command.upgrade(config, "head")
    command.check(config)
    tests = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "--disable-warnings"],
        cwd=ROOT,
        capture_output=True,
        check=True,
        text=True,
        encoding="utf-8",
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
    ).stdout.strip()
    app.mount("/demo", StaticFiles(directory=page_dir, html=True))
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
            write_page(page_dir, {"steps": collect(client, SessionLocal), "tests": tests})
            client.get("/demo/").raise_for_status()
        print(f"Demo ready: {URL}/demo/\n{tests}", flush=True)
        worker.join()
    finally:
        server.should_exit = True
        worker.join(timeout=10)
        engine.dispose()


if __name__ == "__main__":
    try:
        with TemporaryDirectory(prefix="tasktracker-stage06-") as workdir:
            run_demo(Path(workdir))
    except KeyboardInterrupt:
        pass
