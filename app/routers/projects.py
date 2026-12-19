from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Response
from sqlalchemy.orm import Session

from app.authorization import Permissions
from app.database import get_db
from app.errors import problem_responses
from app.repositories.project import ProjectRepository
from app.schemas import MAX_ID, ProjectDetail, ProjectParams, ProjectRead, ProjectWrite
from app.services.project import ProjectService

router = APIRouter(prefix="/projects", tags=["Projects"], responses=problem_responses(422))
ProjectId = Annotated[int, Path(gt=0, le=MAX_ID, description="Project identifier")]


def get_service(db: Annotated[Session, Depends(get_db)]) -> ProjectService:
    return ProjectService(ProjectRepository(db))


Service = Annotated[ProjectService, Depends(get_service)]


@router.get("", response_model=list[ProjectRead])
def list_projects(params: Annotated[ProjectParams, Query()], service: Service, access: Permissions):
    """List projects with their managers. Filter by manager or project name."""
    return service.list_projects(params, access.project_scope())


@router.get("/{project_id}", response_model=ProjectDetail, responses=problem_responses(404))
def get_project(project_id: ProjectId, service: Service, access: Permissions):
    """Read a project, its manager and an ID-ordered summary of its tasks."""
    access.require_project(project_id)
    return service.get(project_id, include_tasks=True, assigned_to=access.assigned_member)


@router.post("", response_model=ProjectRead, status_code=201, responses=problem_responses(404, 409))
def create_project(payload: ProjectWrite, service: Service, access: Permissions):
    """Create a project with an existing user as manager."""
    access.require_project_manager_field(payload.manager_id)
    return service.save(payload)


@router.put("/{project_id}", response_model=ProjectRead, responses=problem_responses(404, 409))
def replace_project(
    project_id: ProjectId, payload: ProjectWrite, service: Service, access: Permissions
):
    """Replace editable fields. An omitted description becomes empty."""
    access.require_project(project_id, manage=True)
    access.require_project_manager_field(payload.manager_id)
    return service.save(payload, project_id)


@router.delete("/{project_id}", status_code=204, responses=problem_responses(404, 409))
def delete_project(project_id: ProjectId, service: Service, access: Permissions) -> Response:
    """Delete an empty project. A project with tasks returns a conflict."""
    access.require_project(project_id, manage=True)
    service.delete(project_id)
    return Response(status_code=204)
