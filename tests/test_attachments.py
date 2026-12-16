import re
from base64 import b64decode

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app.models import Attachment, Task
from app.services import attachments
from app.services.attachments import MAX_FILE_BYTES, MAX_UPLOAD_BYTES

PNG = b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aLuoAAAAASUVORK5CYII="
)


@pytest.mark.parametrize(
    ("name", "content", "media_type"),
    [("note.txt", "Файл для захисту\n".encode(), "text/plain"), ("dot.png", PNG, "image/png")],
)
def test_upload_list_download_and_database(
    client, db, storage, existing_task, name, content, media_type
):
    task_path = f"/tasks/{existing_task.id}"
    path = task_path + "/attachments"
    response = client.post(path, files={"file": (name, content, media_type)})
    assert response.status_code == 201
    metadata = response.json()
    assert metadata == {"id": metadata["id"], "filename": name, "task_id": existing_task.id}
    with db() as session:
        row = session.get(Attachment, metadata["id"])
        assert row.filename == name and row.task_id == existing_task.id
        assert re.fullmatch(r"[a-f0-9]{32}\.(txt|png)", row.storage_path)
        assert (storage / row.storage_path).read_bytes() == content
    assert client.get(path).json() == [metadata]
    downloaded = client.get(f"{path}/{metadata['id']}")
    assert downloaded.status_code == 200 and downloaded.content == content
    assert downloaded.headers["content-disposition"].startswith("attachment;")
    assert downloaded.headers["content-type"].split(";")[0] == media_type
    assert downloaded.headers["x-content-type-options"] == "nosniff"
    assert client.delete(task_path).status_code == 409


@pytest.mark.parametrize(
    ("filename", "content", "media_type", "status"),
    [
        ("bad.csv", b"a,b", "text/csv", 415),
        ("bad.txt", b"words", "image/png", 415),
        ("bad.png", b"not a PNG", "image/png", 415),
        ("bad.txt", b"\xff", "text/plain", 415),
        ("bad.txt", b"abc\0def", "text/plain", 415),
        ("../bad.txt", b"innocent", "text/plain", 422),
        ("empty.txt", b"", "text/plain", 422),
        ("large.txt", b"x" * (MAX_FILE_BYTES + 1), "text/plain", 413),
    ],
)
def test_invalid_upload_creates_no_records_or_files(
    client, db, storage, existing_task, filename, content, media_type, status
):
    response = client.post(
        f"/tasks/{existing_task.id}/attachments", files={"file": (filename, content, media_type)}
    )
    assert response.status_code == status, response.text
    assert response.headers["content-type"] == "application/problem+json"
    with db() as session:
        assert session.scalars(select(Attachment)).all() == []
    assert not list(storage.glob("*"))


def test_file_exactly_at_limit_is_accepted(client, existing_task):
    response = client.post(
        f"/tasks/{existing_task.id}/attachments",
        files={"file": ("large.txt", b"x" * MAX_FILE_BYTES, "text/plain")},
    )
    assert response.status_code == 201


def test_multipart_body_limit_applies_without_content_length(client, db, storage, existing_task):
    request = client.build_request(
        "POST",
        f"/tasks/{existing_task.id}/attachments",
        headers={"content-type": "multipart/form-data; boundary=example"},
        content=iter((b"x" * (MAX_UPLOAD_BYTES // 2), b"x" * MAX_UPLOAD_BYTES)),
    )
    assert "content-length" not in request.headers
    response = client.send(request)
    assert response.status_code == 413
    assert response.headers["content-type"] == "application/problem+json"
    with db() as session:
        assert session.scalars(select(Attachment)).all() == []
    assert not list(storage.glob("*"))


def test_wrong_task_or_missing_file_returns_404(client, db, storage, existing_task):
    response = client.post(
        f"/tasks/{existing_task.id}/attachments",
        files={"file": ("note.txt", b"content", "text/plain")},
    )
    assert response.status_code == 201
    attachment_id = response.json()["id"]
    with db.begin() as session:
        other = Task(title="Other", project_id=existing_task.project_id)
        session.add(other)
        session.flush()
        other_id = other.id
        key = session.get(Attachment, attachment_id).storage_path
    assert client.get(f"/tasks/{other_id}/attachments/{attachment_id}").status_code == 404
    assert client.get("/tasks/9999/attachments").status_code == 404
    (storage / key).unlink()
    assert client.get(f"/tasks/{existing_task.id}/attachments/{attachment_id}").status_code == 404


def test_database_path_cannot_escape_storage(client, db, storage, existing_task):
    outside = storage.parent / "outside.txt"
    outside.write_bytes(b"private test fixture")
    with db.begin() as session:
        record = Attachment(
            filename="note.txt", storage_path="../outside.txt", task_id=existing_task.id
        )
        session.add(record)
        session.flush()
        attachment_id = record.id
    response = client.get(f"/tasks/{existing_task.id}/attachments/{attachment_id}")
    assert response.status_code == 404
    assert outside.read_bytes() not in response.content


def test_failed_database_write_cleans_up_file(client, db, storage, existing_task, monkeypatch):
    def fail_commit(session, detail):
        raise HTTPException(409, detail)

    monkeypatch.setattr(attachments, "commit", fail_commit)
    response = client.post(
        f"/tasks/{existing_task.id}/attachments",
        files={"file": ("note.txt", b"content", "text/plain")},
    )
    assert response.status_code == 409
    assert not list(storage.glob("*"))
    with db() as session:
        assert session.scalars(select(Attachment)).all() == []
