from pathlib import Path
from secrets import token_urlsafe

import httpx
import pytest
from alembic import command
from alembic.config import Config

from app.config import Settings, load_settings, settings
from app.main import create_app
from app.models import Task
from app.services.holidays import HolidayCalendar
from app.services.reports import ReportJobs

HOLIDAY = {
    "date": "2027-01-01",
    "name": "New Year's Day",
    "countryCode": "DE",
    "nationalHoliday": True,
    "holidayTypes": ["Public"],
}
HOLIDAY_ROUTE = "/holidays/DE/2027"
ROOT = Path(__file__).resolve().parents[1]


def test_env_vars_override_dotenv_and_prod_disables_demo(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".env").write_text(
        "APP_ENV=prod\nHOLIDAYS_CACHE_SECONDS=42\nREPORT_DEMO_DELAY_SECONDS=1\n",
        encoding="utf-8",
    )
    monkeypatch.delenv("APP_ENV", raising=False)
    monkeypatch.delenv("REPORT_DEMO_DELAY_SECONDS", raising=False)
    monkeypatch.setenv("HOLIDAYS_CACHE_SECONDS", "60")
    monkeypatch.setenv("JWT_SECRET", token_urlsafe(48))
    config = load_settings()
    assert config.app_env == "prod"
    assert config.holidays_cache_seconds == 60 and config.report_delay == 0
    monkeypatch.setattr(settings, "app_env", "prod")
    assert create_app().docs_url is None and create_app().openapi_url is None


def test_background_report_reads_database(client, db, existing_task):
    project_id = existing_task.project_id
    with db.begin() as session:
        session.add_all(
            [
                Task(title="Completed", project_id=project_id, status="done"),
                Task(title="In progress", project_id=project_id, status="in_progress"),
            ]
        )
    queued = client.post(f"/projects/{project_id}/reports")
    assert queued.status_code == 202
    assert queued.json()["status"] == "pending" and queued.json()["result"] is None
    response = client.get(queued.headers["location"])
    assert response.status_code == 200 and response.json()["status"] == "completed"
    assert response.json()["result"] == {"total": 3, "todo": 1, "in_progress": 1, "done": 1}
    assert client.post("/projects/9999/reports").status_code == 404


def test_missing_project_after_submission_marks_report_failed(db):
    jobs = ReportJobs()
    job = jobs.create(999)
    jobs.run(job.id, db)
    result = jobs.get(job.id)
    assert result.status == "failed" and result.result is None


def test_holiday_cache_hit_and_expiry(client):
    calls = []
    now = [0.0]

    def respond(request):
        calls.append(request)
        return httpx.Response(200, json=[HOLIDAY])

    client.app.state.holidays = HolidayCalendar(
        Settings(holidays_cache_seconds=5),
        clock=lambda: now[0],
        transport=httpx.MockTransport(respond),
    )
    first = client.get(HOLIDAY_ROUTE)
    second = client.get(HOLIDAY_ROUTE)
    assert first.status_code == second.status_code == 200
    assert first.json()["source"] == "upstream" and second.json()["source"] == "cache"
    assert first.json()["holidays"] == second.json()["holidays"]
    assert len(calls) == 1
    assert calls[0].url.path == "/api/v4/Holidays/DE/2027"
    assert calls[0].extensions["timeout"]["read"] == 3.0
    now[0] = 5.0
    assert client.get(HOLIDAY_ROUTE).json()["source"] == "upstream"
    assert len(calls) == 2


@pytest.mark.parametrize(
    ("failure", "expected"),
    [
        ("timeout", 503),
        ("network", 503),
        ("provider-503", 503),
        ("bad-json", 502),
        ("wrong-year", 502),
        ("unknown", 404),
    ],
)
def test_holiday_failures_are_reported_and_not_cached(client, failure, expected):
    requests = []

    def respond(request):
        requests.append(request)
        if failure == "timeout":
            raise httpx.ReadTimeout("Provider timeout", request=request)
        if failure == "network":
            raise httpx.ConnectError("Provider offline", request=request)
        if failure == "provider-503":
            return httpx.Response(503)
        if failure == "bad-json":
            return httpx.Response(200, text="Not JSON")
        if failure == "wrong-year":
            return httpx.Response(200, json=[{**HOLIDAY, "date": "2026-01-01"}])
        return httpx.Response(404)

    client.app.state.holidays = HolidayCalendar(Settings(), transport=httpx.MockTransport(respond))
    for _ in range(2):
        response = client.get(HOLIDAY_ROUTE)
        assert response.status_code == expected
        assert response.headers["content-type"] == "application/problem+json"
        assert response.json()["status"] == expected
    assert len(requests) == 2


def test_migration_adds_index_and_can_be_reversed(db):
    config = Config(ROOT / "alembic.ini")
    config.set_main_option("script_location", str(ROOT / "migrations"))
    engine = db.kw["bind"]
    with engine.begin() as connection:
        config.attributes["connection"] = connection

        def index_columns():
            return [
                row[2]
                for row in connection.exec_driver_sql(
                    "PRAGMA index_info('ix_tasks_project_status_deadline')"
                )
            ]

        assert index_columns() == ["project_id", "status", "deadline", "id"]
        command.downgrade(config, "0001")
        assert not index_columns()
        command.upgrade(config, "head")
        assert index_columns() == ["project_id", "status", "deadline", "id"]
