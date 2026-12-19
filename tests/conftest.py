from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app.database import create_database_engine, get_db
from app.main import create_app
from app.models import Project, Task, User
from app.routers.reports import get_report_sessions
from app.services.attachments import get_attachment_root
from scripts.demo_auth import sign_in_demo

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def db(tmp_path):
    engine = create_database_engine(f"sqlite:///{(tmp_path / 'test.db').as_posix()}")
    config = Config(ROOT / "alembic.ini")
    config.set_main_option("script_location", str(ROOT / "migrations"))
    try:
        with engine.begin() as connection:
            config.attributes["connection"] = connection
            command.upgrade(config, "head")
        yield sessionmaker(bind=engine, expire_on_commit=False)
    finally:
        engine.dispose()


@pytest.fixture
def storage(tmp_path):
    return tmp_path / "attachments"


@pytest.fixture
def anonymous_client(db, storage):
    def get_test_db():
        with db() as session:
            yield session

    app = create_app()
    app.state.auth_session_factory = db
    app.dependency_overrides[get_db] = get_test_db
    app.dependency_overrides[get_attachment_root] = lambda: storage
    app.dependency_overrides[get_report_sessions] = lambda: db
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def client(anonymous_client, db):
    sign_in_demo(anonymous_client, name="Test administrator", role="admin", sessions=db)
    return anonymous_client


@pytest.fixture
def existing_task(db):
    with db.begin() as session:
        manager = User(name="Demo Manager", email="manager@example.test", role="project_manager")
        project = Project(name="Demo Project", manager=manager)
        task = Task(title="Initial task", project=project, assignee=manager)
        session.add(task)
        session.flush()
        return task
