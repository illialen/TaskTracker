"""Measure the actual task-list SQL on disposable SQLite data before and after revision 0002."""

import json
from datetime import date, timedelta
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from alembic import command
from alembic.config import Config

from app.database import create_database_engine
from app.repositories.task import TaskRepository
from app.schemas import TaskParams

ROOT = Path(__file__).resolve().parents[1]
SAMPLE_SIZE = 80_000
RUNS = 31


def seed_benchmark(connection) -> None:
    connection.exec_driver_sql(
        "INSERT INTO users (id,name,email,role) VALUES (1,'Demo','demo@example.test','member')"
    )
    connection.exec_driver_sql(
        "INSERT INTO projects (id,name,description,manager_id) VALUES (?,?,'',1)",
        [(i, f"Project {i}") for i in range(1, 101)],
    )
    start = date(2026, 1, 1)
    deadlines = [(start + timedelta(days=i)).isoformat() for i in range(365)]
    statuses = ("todo", "in_progress", "done")
    for offset in range(0, SAMPLE_SIZE, 5000):
        connection.exec_driver_sql(
            """INSERT INTO tasks (title,description,status,priority,deadline,project_id,assignee_id)
               VALUES (?,'',?,'medium',?,?,1)""",
            [
                (f"Task {i}", statuses[i // 100 % 3], deadlines[i * 37 % 365], i % 100 + 1)
                for i in range(offset, min(offset + 5000, SAMPLE_SIZE))
            ],
        )


def measure(connection, sql: str):
    plan = [row[3] for row in connection.exec_driver_sql("EXPLAIN QUERY PLAN " + sql)]
    for _ in range(5):
        connection.exec_driver_sql(sql).all()
    elapsed = []
    for _ in range(RUNS):
        start = perf_counter_ns()
        rows = connection.exec_driver_sql(sql).all()
        elapsed.append((perf_counter_ns() - start) / 1_000_000)
    return plan, median(elapsed), rows


def run_benchmark() -> dict:
    with TemporaryDirectory(prefix="tasktracker-benchmark-") as directory:
        db_file = Path(directory, "benchmark.db").as_posix()
        engine = create_database_engine(f"sqlite:///{db_file}")
        config = Config(ROOT / "alembic.ini")
        config.set_main_option("script_location", str(ROOT / "migrations"))
        query = TaskRepository.list_query(
            TaskParams(project_id=41, status="in_progress", sort_by="deadline", limit=20)
        )
        sql = str(query.compile(dialect=engine.dialect, compile_kwargs={"literal_binds": True}))
        try:
            with engine.begin() as connection:
                config.attributes["connection"] = connection
                command.upgrade(config, "0001")
                seed_benchmark(connection)
                before_plan, before_ms, before_rows = measure(connection, sql)
                command.upgrade(config, "0002")
                after_plan, after_ms, after_rows = measure(connection, sql)
                sqlite_version = connection.exec_driver_sql("SELECT sqlite_version()").scalar_one()
        finally:
            engine.dispose()
    if not before_rows or before_rows != after_rows:
        raise RuntimeError("The indexed query changed the result")
    if not any("ix_tasks_project_status_deadline" in line for line in after_plan):
        raise RuntimeError("SQLite did not use the index")
    return {
        "sqlite_version": sqlite_version,
        "sample_size": SAMPLE_SIZE,
        "runs": RUNS,
        "rows_returned": len(after_rows),
        "query": sql,
        "before": {"revision": "0001", "median_ms": round(before_ms, 4), "plan": before_plan},
        "after": {"revision": "0002", "median_ms": round(after_ms, 4), "plan": after_plan},
        "speedup": round(before_ms / after_ms, 2),
    }


if __name__ == "__main__":
    print(json.dumps(run_benchmark(), ensure_ascii=False, indent=2))
