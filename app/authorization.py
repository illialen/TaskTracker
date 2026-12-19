from typing import Annotated

from fastapi import Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.authentication import SignedInUser, require_session
from app.database import get_db
from app.models import Project, Task


class Access:
    def __init__(
        self,
        request: Request,
        principal: Annotated[SignedInUser, Depends(require_session)],
        db: Annotated[Session, Depends(get_db)],
    ):
        self.user_id = principal.account.id
        self.role = principal.account.role
        self.db = db
        if db.get_bind().dialect.name == "sqlite":
            # Keep ownership checks and the resource operation in one SQLite snapshot.
            statement = "BEGIN" if request.method in {"GET", "HEAD"} else "BEGIN IMMEDIATE"
            db.connection().exec_driver_sql(statement)

    def require_role(self, *roles: str) -> None:
        if self.role not in roles:
            raise HTTPException(403, "This operation is not allowed for your role")

    @property
    def assigned_member(self) -> int | None:
        return self.user_id if self.role == "member" else None

    def project_scope(self):
        if self.role == "admin":
            return None
        if self.role == "project_manager":
            return Project.manager_id == self.user_id
        self.require_role("member")
        return Project.tasks.any(Task.assignee_id == self.user_id)

    def task_scope(self):
        if self.role == "admin":
            return None
        if self.role == "project_manager":
            return Task.project.has(Project.manager_id == self.user_id)
        self.require_role("member")
        return Task.assignee_id == self.user_id

    def require_project(self, project_id: int, *, manage: bool = False) -> None:
        if manage:
            self.require_role("admin", "project_manager")
        scope = self.project_scope()
        self._require_resource(Project, project_id, scope, "Project")

    def require_task(self, task_id: int, *, manage: bool = False) -> None:
        if manage:
            self.require_role("admin", "project_manager")
        scope = self.task_scope()
        self._require_resource(Task, task_id, scope, "Task")

    def _require_resource(self, model, item_id, scope, label: str) -> None:
        query = select(model.id).where(model.id == item_id)
        if scope is not None:
            query = query.where(scope)
        if self.db.scalar(query) is not None:
            return
        if self.db.get(model, item_id) is None:
            raise HTTPException(404, f"{label} not found")
        raise HTTPException(403, f"You do not have access to this {label.lower()}")

    def require_project_manager_field(self, manager_id: int) -> None:
        self.require_role("admin", "project_manager")
        if self.role == "project_manager" and manager_id != self.user_id:
            raise HTTPException(403, "A manager cannot transfer project ownership")


Permissions = Annotated[Access, Depends(Access)]
