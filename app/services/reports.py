import logging
from threading import Lock
from time import sleep
from typing import Literal
from uuid import UUID, uuid4

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.models import Project, Task

logger = logging.getLogger(__name__)
JobState = Literal["pending", "processing", "completed", "failed"]
TERMINAL_STATES = {"completed", "failed"}


class TaskCounts(BaseModel):
    total: int
    todo: int
    in_progress: int
    done: int


class ReportJob(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: UUID
    project_id: int
    status: JobState
    result: TaskCounts | None = None
    error: str | None = None


class ReportJobs:
    def __init__(self, limit: int = 100):
        self._jobs: dict[UUID, ReportJob] = {}
        self._lock = Lock()
        self._limit = limit

    def create(self, project_id: int) -> ReportJob:
        with self._lock:
            if len(self._jobs) >= self._limit:
                finished = next(
                    (key for key, job in self._jobs.items() if job.status in TERMINAL_STATES), None
                )
                if finished is None:
                    raise HTTPException(503, "Report queue is full")
                del self._jobs[finished]
            job = ReportJob(id=uuid4(), project_id=project_id, status="pending")
            self._jobs[job.id] = job
            return job

    def get(self, job_id: UUID) -> ReportJob:
        with self._lock:
            job = self._jobs.get(job_id)
        if job is None:
            raise HTTPException(404, "Report job not found")
        return job

    def _replace(self, job_id: UUID, **changes) -> ReportJob:
        with self._lock:
            job = self._jobs[job_id].model_copy(update=changes)
            self._jobs[job_id] = job
            return job

    def run(self, job_id: UUID, sessions: sessionmaker[Session], delay: float = 0) -> None:
        job = self._replace(job_id, status="processing")
        try:
            if delay:
                sleep(delay)
            with sessions() as db:
                if db.get(Project, job.project_id) is None:
                    self._replace(job_id, status="failed", error="Project no longer exists")
                    return
                query = (
                    select(Task.status, func.count())
                    .where(Task.project_id == job.project_id)
                    .group_by(Task.status)
                )
                counts = dict(db.execute(query).tuples().all())
            result = TaskCounts(
                total=sum(counts.values()),
                todo=counts.get("todo", 0),
                in_progress=counts.get("in_progress", 0),
                done=counts.get("done", 0),
            )
            self._replace(job_id, status="completed", result=result)
        except Exception:
            logger.exception("Could not generate report %s", job_id)
            self._replace(job_id, status="failed", error="Could not generate report")
