import pytest
from sqlalchemy import func, select

from app.models import Project, Task


def assert_problem(response, status):
    assert response.status_code == status
    assert response.headers["content-type"] == "application/problem+json"
    assert response.json()["status"] == status


def test_project_crud(client, db, existing_task):
    data = {
        "name": "  New project  ",
        "description": "First",
        "manager_id": existing_task.assignee_id,
    }
    response = client.post("/projects", json=data)
    assert response.status_code == 201
    project = response.json()
    assert project["name"] == "New project"
    assert project["manager"]["id"] == data["manager_id"]
    project_id = project["id"]
    path = f"/projects/{project_id}"
    with db() as session:
        assert session.get(Project, project_id).description == "First"
    response = client.get(path)
    assert response.status_code == 200 and response.json()["tasks"] == []
    response = client.put(path, json={**data, "description": "Edited"})
    assert response.status_code == 200 and response.json()["description"] == "Edited"
    with db() as session:
        assert session.get(Project, project_id).description == "Edited"
    response = client.delete(path)
    assert response.status_code == 204 and response.content == b""
    assert_problem(client.get(path), 404)
    with db() as session:
        assert session.get(Project, project_id) is None


def test_task_crud_preserves_links(client, db, existing_task):
    data = {
        "title": "New task",
        "project_id": existing_task.project_id,
        "assignee_id": existing_task.assignee_id,
        "priority": "high",
    }
    response = client.post("/tasks", json=data)
    assert response.status_code == 201
    task = response.json()
    assert task["project"]["id"] == data["project_id"]
    assert task["assignee"]["id"] == data["assignee_id"]
    task_id = task["id"]
    path = f"/tasks/{task_id}"
    assert client.get(path).json()["status"] == "todo"
    assert task_id in [
        row["id"] for row in client.get(f"/projects/{data['project_id']}").json()["tasks"]
    ]
    with db() as session:
        stored = session.get(Task, task_id)
        assert stored.project_id == data["project_id"] and stored.assignee_id == data["assignee_id"]
    response = client.put(path, json={**data, "status": "done", "assignee_id": None})
    assert response.status_code == 200 and response.json()["assignee"] is None
    with db() as session:
        stored = session.get(Task, task_id)
        assert stored.status == "done" and stored.assignee_id is None
    assert client.delete(path).status_code == 204
    assert_problem(client.get(path), 404)
    with db() as session:
        assert session.get(Task, task_id) is None
        assert session.get(Task, existing_task.id) is not None


@pytest.mark.parametrize(
    ("extra", "status"),
    [
        ({"title": " "}, 422),
        ({"status": "closed"}, 422),
        ({"priority": "urgent"}, 422),
        ({"project_id": True}, 422),
        ({"project_id": 9999}, 404),
        ({"assignee_id": 9999}, 404),
    ],
)
def test_task_errors_do_not_create_records(client, db, existing_task, extra, status):
    data = {"title": "New task", "project_id": existing_task.project_id}
    assert_problem(client.post("/tasks", json={**data, **extra}), status)
    with db() as session:
        assert session.scalar(select(func.count(Task.id))) == 1


def test_filters_pagination_and_protected_project(client, db, existing_task):
    data = {"title": "Z review", "project_id": existing_task.project_id, "status": "done"}
    response = client.post("/tasks", json=data)
    assert response.status_code == 201
    task_id = response.json()["id"]
    query = {
        "project_id": existing_task.project_id,
        "status": "done",
        "sort_by": "title",
        "limit": 1,
    }
    assert [row["id"] for row in client.get("/tasks", params=query).json()] == [task_id]
    assert client.get("/tasks", params={**query, "offset": 1}).json() == []
    assert_problem(client.delete(f"/projects/{existing_task.project_id}"), 409)
    with db() as session:
        assert session.get(Task, task_id).project_id == existing_task.project_id


def test_openapi_documents_real_routes_and_problem_media_type(client):
    assert client.get("/health").json()["status"] == "ok"
    assert "Swagger UI" in client.get("/docs").text
    schema = client.get("/openapi.json").json()
    upload = schema["paths"]["/tasks/{task_id}/attachments"]["post"]
    assert upload["description"] and upload["parameters"][0]["description"]
    assert "multipart/form-data" in upload["requestBody"]["content"]
    assert "application/problem+json" in upload["responses"]["413"]["content"]
    doc = schema["paths"]["/tasks/{task_id}/attachments/{attachment_id}"]["get"]
    assert doc["responses"]["200"]["content"]["image/png"]["schema"]["format"] == "binary"
    assert all(
        endpoint.get("description")
        for item in schema["paths"].values()
        for endpoint in item.values()
    )
