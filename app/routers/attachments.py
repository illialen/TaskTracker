from pathlib import Path as FilePath
from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, Path, Request, UploadFile
from fastapi.responses import FileResponse
from fastapi.routing import APIRoute
from sqlalchemy.orm import Session

from app.authorization import Permissions
from app.database import get_db
from app.errors import problem_responses
from app.schemas import MAX_ID, AttachmentRead
from app.services.attachments import (
    FILE_TYPES,
    MAX_UPLOAD_BYTES,
    AttachmentService,
    get_attachment_root,
)

TaskId = Annotated[int, Path(gt=0, le=MAX_ID, description="ID of the parent task")]
AttachmentId = Annotated[int, Path(gt=0, le=MAX_ID, description="ID returned by upload or list")]


class LimitedUploadRoute(APIRoute):
    def get_route_handler(self):
        handle = super().get_route_handler()
        if "POST" not in self.methods:
            return handle

        async def route(request: Request):
            payload = bytearray()
            async for chunk in request.stream():
                if len(payload) + len(chunk) > MAX_UPLOAD_BYTES:
                    raise HTTPException(413, "Multipart request exceeds the attachment limit")
                payload.extend(chunk)

            async def receive():
                return {"type": "http.request", "body": bytes(payload), "more_body": False}

            return await handle(Request(request.scope, receive))

        return route


def get_service(
    db: Annotated[Session, Depends(get_db)],
    root: Annotated[FilePath, Depends(get_attachment_root)],
) -> AttachmentService:
    return AttachmentService(db, root)


router = APIRouter(
    prefix="/tasks/{task_id}/attachments",
    tags=["Attachments"],
    responses=problem_responses(422),
    route_class=LimitedUploadRoute,
)
Service = Annotated[AttachmentService, Depends(get_service)]


@router.post(
    "",
    response_model=AttachmentRead,
    status_code=201,
    response_description="Metadata of the attachment stored for the task",
    responses=problem_responses(400, 404, 409, 413, 415),
)
def upload_attachment(
    task_id: TaskId,
    file: Annotated[UploadFile, File(description="One UTF-8 TXT or PNG file, at most 1 MiB")],
    service: Service,
    access: Permissions,
):
    """Upload a multipart file and attach it to the task. The returned ID identifies the file."""
    access.require_task(task_id)
    return service.save(task_id, file)


@router.get(
    "",
    response_model=list[AttachmentRead],
    response_description="Attachment metadata ordered by ID",
    responses=problem_responses(404),
)
def list_attachments(task_id: TaskId, service: Service, access: Permissions):
    """List attachments linked to the task. File contents are available on the download route."""
    access.require_task(task_id)
    return service.list(task_id)


@router.get(
    "/{attachment_id}",
    response_class=FileResponse,
    responses={
        200: {
            "description": "Original file bytes, returned as a download",
            "headers": {"Content-Disposition": {"schema": {"type": "string"}}},
            "content": {
                media: {"schema": {"type": "string", "format": "binary"}}
                for media in (*FILE_TYPES.values(), "application/octet-stream")
            },
        },
        400: {
            "description": "Malformed HTTP Range header",
            "content": {"text/plain": {"schema": {"type": "string"}}},
        },
        416: {
            "description": "Requested byte range falls outside the file",
            "content": {"text/plain": {"schema": {"type": "string"}}},
        },
        **problem_responses(404),
    },
)
def download_attachment(
    task_id: TaskId, attachment_id: AttachmentId, service: Service, access: Permissions
):
    """Download an attachment belonging to this task using its original filename."""
    access.require_task(task_id)
    attachment, path = service.download(task_id, attachment_id)
    return FileResponse(
        path,
        media_type=FILE_TYPES.get(FilePath(attachment.filename).suffix.lower())
        or "application/octet-stream",
        filename=attachment.filename,
        headers={"X-Content-Type-Options": "nosniff"},
    )
