from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Response
from sqlalchemy.orm import Session

from app.database import get_db
from app.errors import problem_responses
from app.repositories.task import TaskRepository
from app.schemas import MAX_ID, TaskParams, TaskRead, TaskWrite
from app.services.task import TaskService

router = APIRouter(prefix="/tasks", tags=["Tasks"], responses=problem_responses(422))
TaskId = Annotated[int, Path(gt=0, le=MAX_ID)]


def get_service(db: Annotated[Session, Depends(get_db)]) -> TaskService:
    return TaskService(TaskRepository(db))


Service = Annotated[TaskService, Depends(get_service)]


@router.get("", response_model=list[TaskRead])
def list_tasks(params: Annotated[TaskParams, Query()], service: Service):
    return service.list_tasks(params)


@router.get("/{task_id}", response_model=TaskRead, responses=problem_responses(404))
def get_task(task_id: TaskId, service: Service):
    return service.get(task_id, include_links=True)


@router.post("", response_model=TaskRead, status_code=201, responses=problem_responses(404, 409))
def create_task(payload: TaskWrite, service: Service):
    return service.save(payload)


@router.put("/{task_id}", response_model=TaskRead, responses=problem_responses(404, 409))
def replace_task(task_id: TaskId, payload: TaskWrite, service: Service):
    return service.save(payload, task_id)


@router.delete("/{task_id}", status_code=204, responses=problem_responses(404, 409))
def delete_task(task_id: TaskId, service: Service) -> Response:
    service.delete(task_id)
    return Response(status_code=204)
