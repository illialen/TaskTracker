from fastapi import HTTPException
from sqlalchemy.sql import ColumnElement

from app.models import Project, Task, User
from app.repositories.task import TaskRepository
from app.schemas import TaskParams, TaskStatus, TaskWrite
from app.services.transactions import commit


class TaskService:
    def __init__(self, repository: TaskRepository):
        self.repository = repository

    def list_tasks(self, params: TaskParams, scope: ColumnElement[bool] | None) -> list[Task]:
        return self.repository.list_all(params, scope)

    def get(self, task_id: int, *, include_links: bool = False) -> Task:
        task = self.repository.get(task_id, include_links=include_links)
        if task is None:
            raise HTTPException(status_code=404, detail="Task not found")
        return task

    def save(self, payload: TaskWrite, task_id: int | None = None) -> Task:
        db = self.repository.db
        task = Task() if task_id is None else self.get(task_id)
        project = db.get(Project, payload.project_id)
        if project is None:
            raise HTTPException(status_code=404, detail="Project not found")
        assignee = None
        if payload.assignee_id is not None:
            assignee = db.get(User, payload.assignee_id)
            if assignee is None:
                raise HTTPException(status_code=404, detail="Assignee not found")

        task.title = payload.title
        task.description = payload.description
        task.status = payload.status
        task.priority = payload.priority
        task.deadline = payload.deadline
        task.project = project
        task.assignee = assignee
        db.add(task)
        commit(db, "The task conflicts with the current database state")
        return task

    def delete(self, task_id: int):
        db = self.repository.db
        db.delete(self.get(task_id))
        commit(db, "The task still has comments or attachments")

    def set_status(self, task_id: int, status: TaskStatus) -> Task:
        task = self.get(task_id, include_links=True)
        task.status = status
        commit(self.repository.db, "The task conflicts with the current database state")
        return task
