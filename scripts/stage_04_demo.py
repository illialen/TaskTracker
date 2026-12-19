"""Serve a Stage 4 recording page backed by a disposable database and real HTTP requests."""

import json
import os
import subprocess
import sys
from html import escape
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from time import monotonic, sleep

import httpx
import uvicorn
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from starlette.staticfiles import StaticFiles

from scripts.demo_auth import sign_in_demo

HOST = "127.0.0.1"
PORT = 8004
URL = f"http://{HOST}:{PORT}"
ROOT = Path(__file__).resolve().parents[1]
CALENDAR_PATH = "/holidays/DE/2027"


def collect_reports(client: httpx.Client) -> dict:
    projects = client.get("/projects").raise_for_status().json()
    project_id = projects[0]["id"]
    start = monotonic()
    queued = client.post(f"/projects/{project_id}/reports").raise_for_status()
    accepted_ms = (monotonic() - start) * 1000
    states = [queued.json()]
    if queued.status_code != 202 or states[0]["status"] != "pending":
        raise RuntimeError("The report was not queued")
    path = queued.headers["location"]
    while monotonic() - start < 8:
        result = client.get(path).raise_for_status().json()
        if result["status"] != states[-1]["status"]:
            states.append(result)
        if result["status"] == "completed":
            break
        if result["status"] == "failed":
            raise RuntimeError("The demo report failed")
        sleep(0.06)
    if states[-1]["status"] != "completed" or not states[-1]["result"]["total"]:
        raise RuntimeError("The demo report did not finish")
    return {
        "request": f"POST /projects/{project_id}/reports",
        "poll": f"GET {path}",
        "accepted_http": queued.status_code,
        "accepted_ms": round(accepted_ms, 1),
        "completed_ms": round((monotonic() - start) * 1000, 1),
        "states": states,
    }


def collect_holidays(client: httpx.Client, outage_client: TestClient) -> dict:
    fresh = client.get(CALENDAR_PATH).raise_for_status()
    cached = client.get(CALENDAR_PATH).raise_for_status()
    first, second = fresh.json(), cached.json()
    if (
        first["source"] != "upstream"
        or second["source"] != "cache"
        or not first["holidays"]
        or first["holidays"] != second["holidays"]
    ):
        raise RuntimeError("The real holiday lookup or cache verification failed")
    outage = outage_client.get(CALENDAR_PATH)
    if outage.status_code != 503:
        raise RuntimeError("The controlled timeout was not handled")
    return {
        "request": f"GET {CALENDAR_PATH}",
        "provider": "https://nagerholidays.com/api/v4/Holidays/DE/2027",
        "fresh": {
            "http": fresh.status_code,
            "source": first["source"],
            "count": len(first["holidays"]),
            "examples": first["holidays"][:3],
        },
        "cached": {
            "http": cached.status_code,
            "source": second["source"],
            "same_holidays": first["holidays"] == second["holidays"],
        },
        "controlled_timeout": {"http": outage.status_code, "response": outage.json()},
    }


def write_page(directory: Path, evidence: dict) -> None:
    report, calendar, sql = (evidence[key] for key in ("report", "calendar", "benchmark"))
    before, after = sql["before"], sql["after"]
    example_config = escape((ROOT / ".env.example").read_text(encoding="utf-8").strip())
    sample_size = f"{sql['sample_size']:,}".replace(",", " ")
    pr_url = escape(
        os.getenv(
            "TASKTRACKER_STAGE04_PR", "https://github.com/illialen/TaskTracker/tree/stage-04"
        ),
        quote=True,
    )

    def show(value) -> str:
        return escape(json.dumps(value, ensure_ascii=False, indent=2))

    page = f"""<!doctype html>
<html lang="uk"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>TaskTracker · Демонстрація етапу 4</title>
<style>
*{{box-sizing:border-box}}html{{scroll-padding-top:72px}}body{{margin:0;background:#f2f5f8;
color:#172a40;font:17px/1.5 system-ui,sans-serif}}main,nav>div{{max-width:1060px;margin:auto;
padding:12px 20px}}nav{{position:sticky;top:0;background:#e8eff7;border-bottom:1px solid #c6d6e5}}
nav>div{{display:flex;gap:8px 22px;flex-wrap:wrap}}a{{color:#165184;text-underline-offset:3px}}
h1{{font-size:clamp(28px,5vw,47px);line-height:1.13;margin-bottom:8px}}h2{{margin:0;font-size:24px}}
h3{{margin:14px 0 4px}}p{{margin:8px 0}}section{{background:#fff;border:1px solid #d5dfe9;
border-radius:12px;padding:16px 20px;margin:12px 0}}pre{{white-space:pre-wrap;
overflow-wrap:anywhere;background:#eef3f8;padding:12px;border-radius:6px;margin:8px 0;
font:15px/1.4 Consolas,monospace}}strong{{color:#104765}}code{{overflow-wrap:anywhere}}
</style><nav><div><a href="/docs">Swagger</a><a href="#config">Конфігурація</a>
<a href="#report">Фоновий звіт</a>
<a href="#calendar">Свята</a><a href="#sql">Індекс SQLite</a><a href="#tests">Тести</a>
<a href="{pr_url}">GitHub</a></div></nav>
<main><h1>TaskTracker · Етап 4</h1><p>Фактичні відповіді HTTP та вимірювання з окремих демонстраційних баз.</p>
<section id="config"><h2>Конфігурація dev/prod</h2>
<p>Приклад <code>.env.example</code>. У prod вимкнено Swagger і демонстраційну паузу.</p>
<pre>{example_config}</pre></section>
<section id="report"><h2>Фоновий звіт про задачі</h2>
<p><code>{escape(report["request"])}</code> · HTTP 202 за <strong>{report["accepted_ms"]} мс</strong>.
Звіт готовий через <strong>{report["completed_ms"]} мс</strong> від початку запиту.</p>
<p><code>{escape(report["poll"])}</code></p>
<pre>{show(report["states"])}</pre>
<p>Щоб стани були помітні під час запису, демонстраційний процес має налаштовану паузу в 1,3 с.</p></section>
<section id="calendar"><h2>Зовнішній календар і кеш</h2>
<p><code>{escape(calendar["request"])}</code> · <a href="{escape(calendar["provider"])}">Nager.Date</a></p>
<h3>Перший запит · реальний REST-виклик</h3><pre>{show(calendar["fresh"])}</pre>
<h3>Другий запит · кеш</h3><pre>{show(calendar["cached"])}</pre>
<h3>Контрольована імітація тайм-ауту</h3><pre>{show(calendar["controlled_timeout"])}</pre></section>
<section id="sql"><h2>Оптимізація SQLite</h2>
<p>{sample_size} задач · {sql["runs"]} замір після прогріву · однакові {sql["rows_returned"]} рядків.</p>
<h3>До індексу · медіана {before["median_ms"]} мс</h3><pre>{escape(chr(10).join(before["plan"]))}</pre>
<h3>Після індексу · медіана {after["median_ms"]} мс</h3><pre>{escape(chr(10).join(after["plan"]))}</pre>
<p>У цьому вимірюванні запит прискорився в <strong>{sql["speedup"]} раза</strong>.</p>
<details><summary>SQL запиту</summary><pre>{escape(sql["query"])}</pre></details></section>
<section id="tests"><h2>Інтеграційні тести</h2><pre>{escape(evidence["tests"])}</pre>
<p><a href="/demo/evidence.json">Результати цього запуску в JSON</a></p></section></main></html>"""
    (directory / "index.html").write_text(page, encoding="utf-8")
    (directory / "evidence.json").write_text(
        json.dumps(evidence, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def run_demo(directory: Path) -> None:
    os.environ.update(
        APP_ENV="dev",
        DATABASE_URL=f"sqlite:///{(directory / 'demo.db').as_posix()}",
        ATTACHMENT_DIR=str(directory / "uploads"),
        REPORT_DEMO_DELAY_SECONDS="1.3",
        HOLIDAYS_BASE_URL="https://nagerholidays.com",
        HOLIDAYS_TIMEOUT_SECONDS="8",
    )
    from app.config import settings
    from app.database import SessionLocal, engine
    from app.main import app, create_app
    from app.seed import main as seed
    from app.services.holidays import HolidayCalendar
    from scripts.stage_04_benchmark import run_benchmark

    def timeout(request):
        raise httpx.ReadTimeout("Controlled demo timeout", request=request)

    offline = create_app()
    offline.state.holidays = HolidayCalendar(settings, transport=httpx.MockTransport(timeout))
    page_directory = directory / "page"
    page_directory.mkdir()
    config = Config(ROOT / "alembic.ini")
    command.upgrade(config, "head")
    command.check(config)
    seed()
    benchmark = run_benchmark()
    tests = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "--disable-warnings"],
        cwd=ROOT,
        capture_output=True,
        check=True,
        text=True,
        encoding="utf-8",
        env={**os.environ, "PYTHONIOENCODING": "utf-8", "REPORT_DEMO_DELAY_SECONDS": "0"},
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
        with (
            httpx.Client(base_url=URL, timeout=15, trust_env=False) as client,
            TestClient(offline) as offline_client,
        ):
            client.get("/docs").raise_for_status()
            client.get("/openapi.json").raise_for_status()
            sign_in_demo(client, role="admin", sessions=SessionLocal)
            evidence = {
                "report": collect_reports(client),
                "calendar": collect_holidays(client, offline_client),
                "benchmark": benchmark,
                "tests": tests,
            }
            write_page(page_directory, evidence)
            client.get("/demo/").raise_for_status()
        print(f"Demo ready: {URL}/demo/\n{tests}", flush=True)
        worker.join()
    finally:
        server.should_exit = True
        worker.join(timeout=10)
        engine.dispose()


if __name__ == "__main__":
    try:
        with TemporaryDirectory(prefix="tasktracker-stage04-") as workdir:
            run_demo(Path(workdir))
    except KeyboardInterrupt:
        pass
