from secrets import token_urlsafe

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.config import Settings, settings
from app.main import create_app
from app.models import Comment, Project, Task, User
from scripts.demo_auth import demo_account


@pytest.fixture
def roles(anonymous_client, db):
    actors = {}
    for label, role in (
        ("admin", "admin"),
        ("manager", "project_manager"),
        ("other", "project_manager"),
        ("member", "member"),
        ("other_member", "member"),
    ):
        account, tokens = demo_account(anonymous_client, name=label, role=role, sessions=db)
        actors[label] = (account["id"], {"Authorization": f"Bearer {tokens['access_token']}"})
    return actors


@pytest.fixture
def resources(db, roles):
    with db.begin() as session:
        own = Project(name="Manager's project", manager_id=roles["manager"][0])
        other = Project(name="Other project", manager_id=roles["other"][0])
        session.add_all([own, other])
        session.flush()
        tasks = [
            Task(title="Assigned", project_id=own.id, assignee_id=roles["member"][0]),
            Task(
                title="Different assignee", project_id=own.id, assignee_id=roles["other_member"][0]
            ),
            Task(title="Foreign", project_id=other.id, assignee_id=roles["other_member"][0]),
        ]
        session.add_all(tasks)
        session.flush()
        return own.id, other.id, *(item.id for item in tasks)


def test_collections_and_nested_project_data_are_scoped(anonymous_client, roles, resources):
    own, other, assigned, second, foreign = resources
    expected = {
        "admin": ([own, other], [assigned, second, foreign]),
        "manager": ([own], [assigned, second]),
        "member": ([own], [assigned]),
    }
    for role, (projects, tasks) in expected.items():
        _, headers = roles[role]
        assert [
            row["id"] for row in anonymous_client.get("/projects", headers=headers).json()
        ] == projects
        assert [
            row["id"] for row in anonymous_client.get("/tasks", headers=headers).json()
        ] == tasks
    member = roles["member"][1]
    detail = anonymous_client.get(f"/projects/{own}", headers=member)
    assert detail.status_code == 200 and [row["id"] for row in detail.json()["tasks"]] == [assigned]
    assert anonymous_client.get(f"/tasks?project_id={other}", headers=member).json() == []
    assert anonymous_client.get(f"/projects/{other}", headers=member).status_code == 403
    assert anonymous_client.get(f"/tasks/{second}", headers=member).status_code == 403


def test_401_and_403_are_distinct(anonymous_client, roles, resources):
    own, other, *_ = resources
    missing = anonymous_client.get("/projects")
    assert missing.status_code == 401 and missing.headers["www-authenticate"] == "Bearer"
    manager = roles["manager"][1]
    denied = anonymous_client.get(f"/projects/{other}", headers=manager)
    assert denied.status_code == 403 and "www-authenticate" not in denied.headers
    assert denied.headers["content-type"] == "application/problem+json"
    assert anonymous_client.get(f"/projects/{own}", headers=manager).status_code == 200
    assert anonymous_client.get(f"/projects/{other}", headers=roles["admin"][1]).status_code == 200


def test_manager_creates_and_assigns_only_in_own_project(anonymous_client, db, roles, resources):
    own, other, assigned, _, _ = resources
    manager_id, manager = roles["manager"]
    target_user, _ = roles["other_member"]
    project = anonymous_client.post(
        "/projects", headers=manager, json={"name": "Mine", "manager_id": manager_id}
    )
    assert project.status_code == 201
    assert (
        anonymous_client.post(
            "/projects", headers=manager, json={"name": "Other", "manager_id": roles["other"][0]}
        ).status_code
        == 403
    )
    data = {"title": "New", "project_id": own, "assignee_id": target_user}
    new_task = anonymous_client.post("/tasks", headers=manager, json=data)
    assert new_task.status_code == 201
    assert (
        anonymous_client.post(
            "/tasks", headers=manager, json={**data, "project_id": other}
        ).status_code
        == 403
    )
    assert (
        anonymous_client.put(
            f"/tasks/{assigned}", headers=manager, json={**data, "project_id": other}
        ).status_code
        == 403
    )
    assert (
        anonymous_client.put(
            f"/projects/{own}",
            headers=manager,
            json={"name": "Transfer", "manager_id": roles["other"][0]},
        ).status_code
        == 403
    )
    with db() as session:
        assert session.get(Task, new_task.json()["id"]).assignee_id == target_user
        assert session.get(Task, assigned).project_id == own
        assert session.get(Project, own).manager_id == manager_id


def test_only_admin_changes_roles_and_new_role_applies_to_existing_token(
    anonymous_client, db, roles
):
    member_id, member = roles["member"]
    admin_id, admin = roles["admin"]
    path = f"/users/{member_id}/role"
    assert anonymous_client.patch(path, headers=member, json={"role": "admin"}).status_code == 403
    assert (
        anonymous_client.patch(
            path, headers=roles["manager"][1], json={"role": "admin"}
        ).status_code
        == 403
    )
    assert anonymous_client.get("/users", headers=member).status_code == 403
    assert (
        anonymous_client.patch(
            f"/users/{admin_id}/role", headers=admin, json={"role": "member"}
        ).status_code
        == 403
    )
    changed = anonymous_client.patch(path, headers=admin, json={"role": "project_manager"})
    assert changed.status_code == 200 and changed.json()["role"] == "project_manager"
    assert anonymous_client.get("/users", headers=member).status_code == 200
    with db() as session:
        assert session.get(User, member_id).role == "project_manager"


def test_member_can_change_only_status_of_assigned_task(anonymous_client, db, roles, resources):
    own, _, assigned, second, _ = resources
    member_id, member = roles["member"]
    assert (
        anonymous_client.put(
            f"/tasks/{assigned}", headers=member, json={"title": "Changed", "project_id": own}
        ).status_code
        == 403
    )
    assert anonymous_client.delete(f"/tasks/{assigned}", headers=member).status_code == 403
    assert (
        anonymous_client.patch(
            f"/tasks/{second}/status", headers=member, json={"status": "done"}
        ).status_code
        == 403
    )
    path = f"/tasks/{assigned}/status"
    assert (
        anonymous_client.patch(
            path, headers=member, json={"status": "done", "assignee_id": 1}
        ).status_code
        == 422
    )
    assert (
        anonymous_client.patch(path, headers=member, json={"status": "closed"}).status_code == 422
    )
    response = anonymous_client.patch(path, headers=member, json={"status": "done"})
    assert response.status_code == 200 and response.json()["status"] == "done"
    with db() as session:
        stored = session.get(Task, assigned)
        assert (stored.title, stored.assignee_id, stored.status) == ("Assigned", member_id, "done")


def test_comments_are_plain_text_and_author_is_from_session(anonymous_client, db, roles, resources):
    _, _, assigned, _, foreign = resources
    member_id, member = roles["member"]
    body = {"text": "Перевірка позначок <note> та лапок «так»"}
    assert (
        anonymous_client.post(f"/tasks/{foreign}/comments", headers=member, json=body).status_code
        == 403
    )
    path = f"/tasks/{assigned}/comments"
    assert (
        anonymous_client.post(path, headers=member, json={**body, "author_id": 1}).status_code
        == 422
    )
    response = anonymous_client.post(path, headers=member, json=body)
    assert response.status_code == 201 and response.headers["content-type"] == "application/json"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.json()["text"] == body["text"] and response.json()["author_id"] == member_id
    assert anonymous_client.get(path, headers=member).json() == [response.json()]
    with db() as session:
        assert session.get(Comment, response.json()["id"]).text == body["text"]


def test_attachment_and_report_authorization(anonymous_client, roles, resources):
    own, other, assigned, _, foreign = resources
    manager, member = roles["manager"][1], roles["member"][1]
    path = f"/tasks/{assigned}/attachments"
    uploaded = anonymous_client.post(
        path, headers=member, files={"file": ("file.txt", b"sample", "text/plain")}
    )
    assert uploaded.status_code == 201
    att_id = uploaded.json()["id"]
    assert anonymous_client.get(f"{path}/{att_id}", headers=member).content == b"sample"
    assert (
        anonymous_client.get(f"/tasks/{foreign}/attachments/{att_id}", headers=member).status_code
        == 403
    )
    assert anonymous_client.get(f"{path}/{att_id}", headers=roles["other"][1]).status_code == 403
    assert anonymous_client.post(f"/projects/{other}/reports", headers=manager).status_code == 403
    assert anonymous_client.post(f"/projects/{own}/reports", headers=member).status_code == 403
    report = anonymous_client.post(f"/projects/{own}/reports", headers=manager)
    assert report.status_code == 202
    assert (
        anonymous_client.get(report.headers["location"], headers=roles["other"][1]).status_code
        == 403
    )
    assert anonymous_client.get(report.headers["location"], headers=manager).status_code == 200


def test_cors_preflight_allowed_and_disallowed(anonymous_client):
    def preflight(origin):
        return anonymous_client.options(
            "/tasks",
            headers={
                "Origin": origin,
                "Access-Control-Request-Method": "GET",
                "Access-Control-Request-Headers": "authorization",
            },
        )

    allow = preflight("http://localhost:5173")
    deny = preflight("https://outside.example.com")
    assert (
        allow.status_code == 200
        and allow.headers["access-control-allow-origin"] == "http://localhost:5173"
    )
    assert "authorization" in allow.headers["access-control-allow-headers"].lower()
    assert "access-control-allow-credentials" not in allow.headers
    assert deny.status_code == 400 and "access-control-allow-origin" not in deny.headers
    assert "nosniff" == deny.headers["x-content-type-options"]


def test_production_https_redirect_and_headers(monkeypatch):
    monkeypatch.setattr(settings, "app_env", "prod")
    monkeypatch.setattr(settings, "require_https", True)
    monkeypatch.setattr(settings, "jwt_secret", Settings(jwt_secret=token_urlsafe(48)).jwt_secret)
    with TestClient(create_app(), base_url="http://testserver") as client:
        redirect = client.get("/docs", follow_redirects=False)
        https = client.get("https://testserver/docs")
    assert redirect.status_code == 307 and redirect.headers["location"] == "https://testserver/docs"
    assert "strict-transport-security" not in redirect.headers
    assert https.status_code == 404 and "strict-transport-security" in https.headers
    assert https.headers["x-frame-options"] == "DENY"
    assert "frame-ancestors 'none'" in https.headers["content-security-policy"]


def test_cors_configuration_requires_explicit_origins():
    with pytest.raises(ValidationError):
        Settings(cors_origins="*")
    with pytest.raises(ValidationError):
        Settings(cors_origins="https://example.com/some/path")
    assert Settings(
        cors_origins="https://work.example.com/,http://localhost:1234"
    ).allowed_origins == ["https://work.example.com", "http://localhost:1234"]
