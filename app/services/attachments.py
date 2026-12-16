from pathlib import Path
from unicodedata import category
from uuid import uuid4

from fastapi import HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Attachment, Task
from app.services.transactions import commit

MAX_FILE_BYTES = 1024 * 1024
MAX_UPLOAD_BYTES = MAX_FILE_BYTES + 64 * 1024
FILE_TYPES = {".txt": "text/plain", ".png": "image/png"}
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def get_attachment_root() -> Path:
    return settings.attachment_dir


def validated_file(upload: UploadFile) -> tuple[str, bytes]:
    name = upload.filename or ""
    if (
        not name
        or len(name) > 255
        or any(char in '/\\:"<>|?*' or category(char).startswith("C") for char in name)
        or name.endswith((".", " "))
    ):
        raise HTTPException(422, "Invalid attachment filename")
    suffix = Path(name).suffix.lower()
    media_type = (upload.content_type or "").split(";", 1)[0].strip().lower()
    if FILE_TYPES.get(suffix) != media_type:
        raise HTTPException(415, "Only UTF-8 TXT and PNG attachments are supported")

    content = upload.file.read(MAX_FILE_BYTES + 1)
    if len(content) > MAX_FILE_BYTES:
        raise HTTPException(413, "Attachment exceeds 1 MiB")
    if not content:
        raise HTTPException(422, "Attachment is empty")
    if suffix == ".txt":
        try:
            content.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise HTTPException(415, "TXT attachments must contain UTF-8 text") from exc
        if b"\0" in content:
            raise HTTPException(415, "TXT attachments must not contain NUL bytes")
    elif not content.startswith(PNG_SIGNATURE):
        raise HTTPException(415, "Attachment does not have a PNG signature")
    return name, content


class AttachmentService:
    def __init__(self, db: Session, root: Path):
        self.db = db
        self.root = root.resolve()

    def require_task(self, task_id: int) -> None:
        if self.db.get(Task, task_id) is None:
            raise HTTPException(404, "Task not found")

    def list(self, task_id: int) -> list[Attachment]:
        self.require_task(task_id)
        query = select(Attachment).where(Attachment.task_id == task_id).order_by(Attachment.id)
        return list(self.db.scalars(query))

    def save(self, task_id: int, upload: UploadFile) -> Attachment:
        self.require_task(task_id)
        filename, content = validated_file(upload)
        self.root.mkdir(parents=True, exist_ok=True)
        storage_path = self.root / f"{uuid4().hex}{Path(filename).suffix.lower()}"
        # Exclusive creation also guarantees an existing file cannot be overwritten.
        target = storage_path.open("xb")
        try:
            with target:
                target.write(content)
            attachment = Attachment(
                filename=filename, task_id=task_id, storage_path=storage_path.name
            )
            self.db.add(attachment)
            commit(self.db, "The attachment conflicts with the current database state")
        except BaseException:
            storage_path.unlink(missing_ok=True)
            raise
        return attachment

    def download(self, task_id: int, attachment_id: int) -> tuple[Attachment, Path]:
        query = select(Attachment).where(
            Attachment.id == attachment_id, Attachment.task_id == task_id
        )
        attachment = self.db.scalar(query)
        if attachment is None:
            raise HTTPException(404, "Attachment not found for this task")
        key = attachment.storage_path
        if not key or any(char in "/\\:" for char in key):
            raise HTTPException(404, "Attachment file unavailable")
        try:
            path = (self.root / key).resolve()
            available = path.parent == self.root and path.is_file()
        except (OSError, RuntimeError, ValueError):
            available = False
        if not available:
            raise HTTPException(404, "Attachment file unavailable")
        return attachment, path
