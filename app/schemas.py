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


class ProjectWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Name
    description: Description = ""
    manager_id: BodyId


class TaskWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")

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

    limit: int = Field(default=20, ge=1, le=100)
    offset: int = Field(default=0, ge=0, le=MAX_ID)


class ProjectParams(ListParams):
    manager_id: PositiveId | None = None
    q: Name | None = None
    sort_by: Literal["id", "name"] = "id"
    order: Literal["asc", "desc"] = "asc"


class TaskParams(ListParams):
    project_id: PositiveId | None = None
    assignee_id: PositiveId | None = None
    status: TaskStatus | None = None
    priority: TaskPriority | None = None
    sort_by: Literal["id", "title", "deadline"] = "id"
    order: Literal["asc", "desc"] = "asc"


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
    tasks: list[TaskSummary]


class TaskRead(TaskSummary):
    description: str
    deadline: datetime | None
    project_id: int
    assignee_id: int | None
    project: ProjectSummary
    assignee: UserRead | None
