from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload
from sqlalchemy.sql import ColumnElement

from app.models import Task
from app.schemas import TaskParams


class TaskRepository:
    def __init__(self, db: Session):
        self.db = db

    def list_all(self, params: TaskParams, scope: ColumnElement[bool] | None = None) -> list[Task]:
        return list(self.db.scalars(self.list_query(params, scope)))

    @staticmethod
    def list_query(params: TaskParams, scope: ColumnElement[bool] | None = None):
        query = select(Task).options(joinedload(Task.project), joinedload(Task.assignee))
        if scope is not None:
            query = query.where(scope)
        for column, value in (
            (Task.status, params.status),
            (Task.priority, params.priority),
            (Task.project_id, params.project_id),
            (Task.assignee_id, params.assignee_id),
        ):
            if value is not None:
                query = query.where(column == value)

        column = {"id": Task.id, "title": Task.title, "deadline": Task.deadline}[params.sort_by]
        order = column.desc() if params.order == "desc" else column.asc()
        return query.order_by(order, Task.id).offset(params.offset).limit(params.limit)

    def get(self, task_id: int, *, include_links: bool = False) -> Task | None:
        if include_links:
            query = (
                select(Task)
                .where(Task.id == task_id)
                .options(joinedload(Task.project), joinedload(Task.assignee))
            )
            return self.db.scalar(query)
        return self.db.get(Task, task_id)
