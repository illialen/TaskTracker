from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Response
from sqlalchemy.orm import Session

from app.database import get_db
from app.errors import problem_responses
from app.repositories.project import ProjectRepository
from app.schemas import MAX_ID, ProjectDetail, ProjectParams, ProjectRead, ProjectWrite
from app.services.project import ProjectService

router = APIRouter(prefix="/projects", tags=["Projects"], responses=problem_responses(422))
ProjectId = Annotated[int, Path(gt=0, le=MAX_ID)]


def get_service(db: Annotated[Session, Depends(get_db)]) -> ProjectService:
    return ProjectService(ProjectRepository(db))


Service = Annotated[ProjectService, Depends(get_service)]


@router.get("", response_model=list[ProjectRead])
def list_projects(params: Annotated[ProjectParams, Query()], service: Service):
    return service.list_projects(params)


@router.get("/{project_id}", response_model=ProjectDetail, responses=problem_responses(404))
def get_project(project_id: ProjectId, service: Service):
    return service.get(project_id, include_tasks=True)


@router.post("", response_model=ProjectRead, status_code=201, responses=problem_responses(404, 409))
def create_project(payload: ProjectWrite, service: Service):
    return service.save(payload)


@router.put("/{project_id}", response_model=ProjectRead, responses=problem_responses(404, 409))
def replace_project(project_id: ProjectId, payload: ProjectWrite, service: Service):
    return service.save(payload, project_id)


@router.delete("/{project_id}", status_code=204, responses=problem_responses(404, 409))
def delete_project(project_id: ProjectId, service: Service) -> Response:
    service.delete(project_id)
    return Response(status_code=204)
