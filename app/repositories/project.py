from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload, selectinload
from sqlalchemy.sql import ColumnElement

from app.models import Project, Task
from app.schemas import ProjectParams


class ProjectRepository:
    def __init__(self, db: Session):
        self.db = db

    def list_all(
        self, params: ProjectParams, scope: ColumnElement[bool] | None = None
    ) -> list[Project]:
        query = select(Project).options(joinedload(Project.manager))
        if scope is not None:
            query = query.where(scope)
        if params.manager_id is not None:
            query = query.where(Project.manager_id == params.manager_id)
        if params.q is not None:
            query = query.where(Project.name.icontains(params.q, autoescape=True))

        column = {"id": Project.id, "name": Project.name}[params.sort_by]
        order = column.desc() if params.order == "desc" else column.asc()
        query = query.order_by(order, Project.id).offset(params.offset).limit(params.limit)
        return list(self.db.scalars(query))

    def get(
        self, project_id: int, *, include_tasks: bool = False, assigned_to: int | None = None
    ) -> Project | None:
        if include_tasks:
            tasks = Project.tasks
            if assigned_to is not None:
                tasks = tasks.and_(Task.assignee_id == assigned_to)
            query = (
                select(Project)
                .where(Project.id == project_id)
                .options(joinedload(Project.manager), selectinload(tasks))
            )
            return self.db.scalar(query)
        return self.db.get(Project, project_id)
