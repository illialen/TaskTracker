"""Serve a disposable Stage 3 Swagger and a page with real demonstration results."""

import json
import os
import subprocess
import sys
from hashlib import sha256
from html import escape
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from time import monotonic, sleep

import httpx
import uvicorn
from alembic import command
from alembic.config import Config
from starlette.staticfiles import StaticFiles

from scripts.demo_auth import sign_in_demo

HOST = "127.0.0.1"
PORT = 8003
BASE_URL = f"http://{HOST}:{PORT}"
ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "docs" / "stage-03" / "demo_files"
PR_URL = "https://github.com/illialen/TaskTracker/pulls?q=is%3Apr+head%3Astage-03"


def status(response: httpx.Response, expected: int) -> httpx.Response:
    if response.status_code != expected:
        raise RuntimeError(
            f"{response.request.url}: expected {expected}, got {response.status_code}"
        )
    return response


def render_step(label: str, response: httpx.Response, content) -> str:
    if not isinstance(content, str):
        content = json.dumps(content, ensure_ascii=False, indent=2)
    target = response.request.url.raw_path.decode("ascii")
    return (
        f"<section><h2>{escape(label)} <span>HTTP {response.status_code}</span></h2>"
        f"<p><code>{response.request.method} {escape(target)}</code></p>"
        f"<pre>{escape(content)}</pre></section>"
    )


def collect_results(client: httpx.Client):
    task = status(client.get("/tasks"), 200).json()[0]
    collection = f"/tasks/{task['id']}/attachments"
    original = (FIXTURES / "demo.txt").read_bytes()
    uploaded = status(
        client.post(collection, files={"file": ("demo.txt", original, "text/plain")}), 201
    )
    listed = status(client.get(collection), 200)
    if listed.json() != [uploaded.json()]:
        raise RuntimeError("The attachment list does not contain the uploaded file")
    download_path = f"{collection}/{uploaded.json()['id']}"
    downloaded = status(client.get(download_path), 200)
    if (
        downloaded.content != original
        or "attachment" not in downloaded.headers["content-disposition"]
    ):
        raise RuntimeError("The download differs from the original upload")
    csv = (FIXTURES / "blocked.csv").read_bytes()
    invalid = status(client.post(collection, files={"file": ("blocked.csv", csv, "text/csv")}), 415)
    large = b"x" * (1024 * 1024 + 1)
    oversized = status(
        client.post(collection, files={"file": ("oversized.txt", large, "text/plain")}), 413
    )
    checksum = sha256(original).hexdigest()
    download = (
        f"{downloaded.headers['content-disposition']}\n"
        f"SHA-256 початкового файлу: {checksum}\n"
        f"SHA-256 завантаженої копії: {sha256(downloaded.content).hexdigest()}\n\n"
        f"{downloaded.text}"
    )
    good = [
        render_step("Завантаження demo.txt", uploaded, uploaded.json()),
        render_step("Список вкладень задачі", listed, listed.json()),
        render_step("Скачування файлу і звірка байтів", downloaded, download),
    ]
    errors = [
        render_step("Заборонений тип blocked.csv", invalid, invalid.json()),
        render_step(
            f"TXT розміром {len(large):,} байтів".replace(",", " "), oversized, oversized.json()
        ),
    ]
    return download_path, "".join(good), "".join(errors)


def write_page(directory: Path, download: str, files: str, errors: str, tests: str) -> None:
    page = f"""<!doctype html>
<html lang="uk"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>TaskTracker · Демонстрація етапу 3</title>
<style>
*{{box-sizing:border-box}}html{{scroll-padding-top:65px}}body{{margin:0;background:#f2f5f8;
color:#172a40;font:17px/1.5 system-ui,sans-serif}}main,nav>div{{max-width:980px;margin:auto;
padding:12px 20px}}nav{{position:sticky;top:0;background:#e8eff7;border-bottom:1px solid #c6d6e5}}
nav>div{{display:flex;gap:8px 22px;flex-wrap:wrap}}a{{color:#165184;text-underline-offset:3px}}
h1{{font-size:clamp(28px,5vw,47px);line-height:1.13;margin-bottom:8px}}h2{{margin:0;font-size:23px}}
p{{margin:8px 0}}section{{background:#fff;border:1px solid #d5dfe9;border-radius:12px;
padding:16px 20px;margin:12px 0}}span{{padding:3px 7px;background:#dcedf7;border-radius:6px;
font-size:15px;white-space:nowrap}}pre{{white-space:pre-wrap;overflow-wrap:anywhere;background:#eef3f8;
padding:12px;border-radius:6px;margin:10px 0 0;font:15px/1.4 Consolas,monospace}}
</style><nav><div><a href="/docs">Swagger</a><a href="#files">Файли</a><a href="#errors">Помилки</a>
<a href="#tests">Тести</a><a href="#github">GitHub</a></div></nav>
<main><h1>TaskTracker · Етап 3</h1><p>Фактичні відповіді локального сервера з тимчасовою SQLite-базою.
<a href="/openapi.json">Специфікація OpenAPI</a></p>
<h2 id="files">Завантаження та отримання вкладення</h2>{files}
<p>Щоб повторити скачування через <a href="/docs">Swagger</a>, авторизуйся й виконай
<code>GET {escape(download)}</code>.</p>
<h2 id="errors">Валідація файлів</h2>{errors}
<section id="tests"><h2>Інтеграційні тести</h2><p><code>python -m pytest -q</code></p>
<pre>{escape(tests)}</pre></section>
<section id="github"><h2>Код етапу</h2><p><a href="{escape(PR_URL)}">Pull Request гілки stage-03</a></p>
</section></main></html>"""
    (directory / "index.html").write_text(page, encoding="utf-8")


def run_demo(directory: Path) -> None:
    os.environ["DATABASE_URL"] = f"sqlite:///{(directory / 'demo.db').as_posix()}"
    os.environ["ATTACHMENT_DIR"] = str(directory / "uploads")
    from app.database import SessionLocal, engine
    from app.main import app
    from app.seed import main as seed

    page_directory = directory / "page"
    page_directory.mkdir()
    alembic = Config(ROOT / "alembic.ini")
    command.upgrade(alembic, "head")
    command.check(alembic)
    seed()
    checks = subprocess.run(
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
            raise RuntimeError(f"Uvicorn could not start on {BASE_URL}")
        with httpx.Client(base_url=BASE_URL, timeout=5, trust_env=False) as client:
            status(client.get("/docs"), 200)
            status(client.get("/openapi.json"), 200)
            sign_in_demo(client, role="admin", sessions=SessionLocal)
            download, files, errors = collect_results(client)
            write_page(page_directory, download, files, errors, checks)
            status(client.get("/demo/"), 200)
        print(f"Demo ready: {BASE_URL}/demo/\n{checks}", flush=True)
        worker.join()
    finally:
        server.should_exit = True
        worker.join(timeout=10)
        engine.dispose()


if __name__ == "__main__":
    try:
        with TemporaryDirectory(prefix="tasktracker-stage03-") as workdir:
            run_demo(Path(workdir))
    except KeyboardInterrupt:
        pass
