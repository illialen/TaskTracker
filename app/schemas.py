from datetime import datetime, timezone
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

MAX_ID = 2**63 - 1
PositiveId = Annotated[int, Field(gt=0, le=MAX_ID)]
BodyId = Annotated[int, Field(strict=True, gt=0, le=MAX_ID)]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=150)]
Description = Annotated[str, StringConstraints(max_length=4000)]
TaskStatus = Literal["todo", "in_progress", "done"]
TaskPriority = Literal["low", "medium", "high"]
Role = Literal["admin", "project_manager", "member"]


class RoleWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: Role


class TaskStatusWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: TaskStatus


class CommentWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class CommentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    task_id: int
    author_id: int
    text: str


class ProjectWrite(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [{"name": "Course project", "description": "Demo project", "manager_id": 1}]
        },
    )

    name: Name
    description: Description = ""
    manager_id: BodyId


class TaskWrite(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [{"title": "Review", "project_id": 2, "status": "todo", "assignee_id": 1}]
        },
    )

    title: Name
    description: Description = ""
    status: TaskStatus = "todo"
    priority: TaskPriority = "medium"
    deadline: datetime | None = None
    project_id: BodyId
    assignee_id: BodyId | None = None

    @field_validator("deadline", mode="before")
    @classmethod
    def parse_deadline(cls, value):
        if value is None:
            return None
        if not isinstance(value, str) or len(value) <= 10:
            raise ValueError("Use an ISO 8601 date-time string")
        try:
            deadline = datetime.fromisoformat(value)
            if deadline.tzinfo is not None:
                deadline = deadline.astimezone(timezone.utc).replace(tzinfo=None)
        except (ValueError, OverflowError) as exc:
            raise ValueError("Use an ISO 8601 date-time within the supported UTC range") from exc
        return deadline


class ListParams(BaseModel):
    model_config = ConfigDict(extra="forbid")

    limit: int = Field(default=20, ge=1, le=100, description="Maximum number of returned rows")
    offset: int = Field(default=0, ge=0, le=MAX_ID, description="Number of matching rows to skip")


class ProjectParams(ListParams):
    manager_id: PositiveId | None = Field(default=None, description="Filter by manager ID")
    q: Name | None = Field(default=None, description="Search for part of the project name")
    sort_by: Literal["id", "name"] = Field(default="id", description="Sort column")
    order: Literal["asc", "desc"] = Field(default="asc", description="Sort direction")


class TaskParams(ListParams):
    project_id: PositiveId | None = Field(default=None, description="Filter by project ID")
    assignee_id: PositiveId | None = Field(default=None, description="Filter by assignee ID")
    status: TaskStatus | None = Field(default=None, description="Filter by current status")
    priority: TaskPriority | None = Field(default=None, description="Filter by priority")
    sort_by: Literal["id", "title", "deadline"] = Field(default="id", description="Sort column")
    order: Literal["asc", "desc"] = Field(default="asc", description="Sort direction")


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    role: str


class ProjectSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str


class ProjectRead(ProjectSummary):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "id": 2,
                    "name": "Course project",
                    "description": "Demo project",
                    "manager_id": 1,
                    "manager": {"id": 1, "name": "Demo Manager", "role": "project_manager"},
                }
            ]
        }
    )

    description: str
    manager_id: int
    manager: UserRead


class TaskSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    status: TaskStatus
    priority: TaskPriority


class ProjectDetail(ProjectRead):
    model_config = ConfigDict(json_schema_extra={})

    tasks: list[TaskSummary]


class TaskRead(TaskSummary):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "id": 3,
                    "title": "Review",
                    "status": "todo",
                    "priority": "medium",
                    "description": "",
                    "deadline": None,
                    "project_id": 2,
                    "assignee_id": None,
                    "project": {"id": 2, "name": "Course project"},
                    "assignee": None,
                }
            ]
        }
    )

    description: str
    deadline: datetime | None
    project_id: int
    assignee_id: int | None
    project: ProjectSummary
    assignee: UserRead | None


class AttachmentRead(BaseModel):
    model_config = ConfigDict(
        from_attributes=True,
        json_schema_extra={"examples": [{"id": 7, "filename": "demo.txt", "task_id": 3}]},
    )

    id: int
    filename: str
    task_id: int
