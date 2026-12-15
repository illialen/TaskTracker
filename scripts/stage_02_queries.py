"""Compare SQL statement counts during serialization on an isolated SQLite database."""

import os
from pathlib import Path
from tempfile import TemporaryDirectory

from alembic import command
from alembic.config import Config
from sqlalchemy import event, select


def main():
    with TemporaryDirectory(prefix="tasktracker-queries-") as directory:
        os.environ["DATABASE_URL"] = f"sqlite:///{Path(directory, 'queries.db').as_posix()}"
        measure()


def measure():
    # Import the application only after DATABASE_URL points to a new temporary database.
    from app.database import SessionLocal, engine
    from app.models import Project, Task, User
    from app.repositories.project import ProjectRepository
    from app.repositories.task import TaskRepository
    from app.schemas import ProjectDetail, ProjectParams, ProjectRead, TaskParams, TaskRead

    try:
        command.upgrade(Config("alembic.ini"), "head")
        with SessionLocal.begin() as db:
            projects = []
            for index in range(10):
                user = User(name=f"Demo user {index}", email=f"demo-{index}@example.test")
                project = Project(name=f"Demo project {index}", manager=user)
                projects.append(project)
                db.add(Task(title=f"Demo task {index}", project=project, assignee=user))
            db.flush()
            first_project_id = projects[0].id

        def count(load, schema, *, collection=True):
            statements = []

            def record(conn, cursor, statement, parameters, context, executemany):
                statements.append(statement)

            with SessionLocal() as db:
                event.listen(engine, "before_cursor_execute", record)
                try:
                    result = load(db)
                    if collection:
                        for item in result:
                            schema.model_validate(item).model_dump(mode="json")
                    else:
                        schema.model_validate(result).model_dump(mode="json")
                finally:
                    event.remove(engine, "before_cursor_execute", record)
            return len(statements)

        print("Resource  Items  Lazy  Eager")
        for size in (1, 10):
            lazy_projects = count(
                lambda db: db.scalars(select(Project).order_by(Project.id).limit(size)),
                ProjectRead,
            )
            eager_projects = count(
                lambda db: ProjectRepository(db).list_all(ProjectParams(limit=size)),
                ProjectRead,
            )
            lazy_tasks = count(
                lambda db: db.scalars(select(Task).order_by(Task.id).limit(size)),
                TaskRead,
            )
            eager_tasks = count(
                lambda db: TaskRepository(db).list_all(TaskParams(limit=size)),
                TaskRead,
            )
            print(f"Projects  {size:>5}  {lazy_projects:>4}  {eager_projects:>5}")
            print(f"Tasks     {size:>5}  {lazy_tasks:>4}  {eager_tasks:>5}")
            assert (lazy_projects, eager_projects) == (1 + size, 1)
            assert (lazy_tasks, eager_tasks) == (1 + 2 * size, 1)

        detail = count(
            lambda db: ProjectRepository(db).get(first_project_id, include_tasks=True),
            ProjectDetail,
            collection=False,
        )
        print(f"Project detail with tasks: {detail} SQL statements")
        assert detail == 2
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
