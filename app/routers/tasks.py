from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Response
from sqlalchemy.orm import Session

from app.authorization import Permissions
from app.database import get_db
from app.errors import problem_responses
from app.repositories.task import TaskRepository
from app.schemas import MAX_ID, TaskParams, TaskRead, TaskStatusWrite, TaskWrite
from app.services.task import TaskService

router = APIRouter(prefix="/tasks", tags=["Tasks"], responses=problem_responses(422))
TaskId = Annotated[int, Path(gt=0, le=MAX_ID, description="Task identifier")]


def get_service(db: Annotated[Session, Depends(get_db)]) -> TaskService:
    return TaskService(TaskRepository(db))


Service = Annotated[TaskService, Depends(get_service)]


@router.get("", response_model=list[TaskRead])
def list_tasks(params: Annotated[TaskParams, Query()], service: Service, access: Permissions):
    """List tasks with their linked resources. Combine filters to narrow the results."""
    return service.list_tasks(params, access.task_scope())


@router.get("/{task_id}", response_model=TaskRead, responses=problem_responses(404))
def get_task(task_id: TaskId, service: Service, access: Permissions):
    """Read a task with its project and, if assigned, its assignee."""
    access.require_task(task_id)
    return service.get(task_id, include_links=True)


@router.post("", response_model=TaskRead, status_code=201, responses=problem_responses(404, 409))
def create_task(payload: TaskWrite, service: Service, access: Permissions):
    """Create a task in an existing project. Assign it to an existing user if needed."""
    access.require_project(payload.project_id, manage=True)
    return service.save(payload)


@router.put("/{task_id}", response_model=TaskRead, responses=problem_responses(404, 409))
def replace_task(task_id: TaskId, payload: TaskWrite, service: Service, access: Permissions):
    """Replace editable fields. Omitted optional fields revert to their defaults."""
    access.require_task(task_id, manage=True)
    access.require_project(payload.project_id, manage=True)
    return service.save(payload, task_id)


@router.patch("/{task_id}/status", response_model=TaskRead, responses=problem_responses(404, 409))
def change_task_status(
    task_id: TaskId, payload: TaskStatusWrite, service: Service, access: Permissions
):
    """Change only the status of an accessible task, including assignments to a member."""
    access.require_task(task_id)
    return service.set_status(task_id, payload.status)


@router.delete("/{task_id}", status_code=204, responses=problem_responses(404, 409))
def delete_task(task_id: TaskId, service: Service, access: Permissions) -> Response:
    """Delete a task without comments or attachments. Dependent records cause a conflict."""
    access.require_task(task_id, manage=True)
    service.delete(task_id)
    return Response(status_code=204)
