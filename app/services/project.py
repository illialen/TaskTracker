from fastapi import HTTPException
from sqlalchemy.sql import ColumnElement

from app.models import Project, User
from app.repositories.project import ProjectRepository
from app.schemas import ProjectParams, ProjectWrite
from app.services.transactions import commit


class ProjectService:
    def __init__(self, repository: ProjectRepository):
        self.repository = repository

    def list_projects(
        self, params: ProjectParams, scope: ColumnElement[bool] | None
    ) -> list[Project]:
        return self.repository.list_all(params, scope)

    def get(
        self, project_id: int, *, include_tasks: bool = False, assigned_to: int | None = None
    ) -> Project:
        project = self.repository.get(
            project_id, include_tasks=include_tasks, assigned_to=assigned_to
        )
        if project is None:
            raise HTTPException(status_code=404, detail="Project not found")
        return project

    def save(self, payload: ProjectWrite, project_id: int | None = None) -> Project:
        db = self.repository.db
        project = Project() if project_id is None else self.get(project_id)
        manager = db.get(User, payload.manager_id)
        if manager is None:
            raise HTTPException(status_code=404, detail="Manager not found")
        if manager.role not in {"admin", "project_manager"}:
            raise HTTPException(422, "A project must be assigned to a manager or administrator")
        project.name = payload.name
        project.description = payload.description
        project.manager = manager
        db.add(project)
        commit(db, "The project conflicts with the current database state")
        return project

    def delete(self, project_id: int):
        db = self.repository.db
        db.delete(self.get(project_id))
        commit(db, "The project still has tasks")
