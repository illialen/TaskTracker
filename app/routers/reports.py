from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session, sessionmaker

from app.config import settings
from app.database import SessionLocal, get_db
from app.errors import problem_responses
from app.models import Project
from app.routers.projects import ProjectId
from app.services.reports import ReportJob, ReportJobs

router = APIRouter(tags=["Reports"], responses=problem_responses(404, 422))


def get_report_jobs(request: Request) -> ReportJobs:
    return request.app.state.report_jobs


def get_report_sessions() -> sessionmaker[Session]:
    return SessionLocal


@router.post(
    "/projects/{project_id}/reports",
    status_code=202,
    response_model=ReportJob,
    response_description="Report queued. Follow the Location header to read its status.",
    responses=problem_responses(503),
)
def request_report(
    project_id: ProjectId,
    background: BackgroundTasks,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
    jobs: Annotated[ReportJobs, Depends(get_report_jobs)],
    sessions: Annotated[sessionmaker[Session], Depends(get_report_sessions)],
) -> ReportJob:
    """Queue a task-count report for a project and return immediately."""
    if db.get(Project, project_id) is None:
        raise HTTPException(404, "Project not found")
    job = jobs.create(project_id)
    background.add_task(jobs.run, job.id, sessions, settings.report_delay)
    response.headers["Location"] = f"/reports/{job.id}"
    return job


@router.get("/reports/{job_id}", response_model=ReportJob)
def get_report(job_id: UUID, jobs: Annotated[ReportJobs, Depends(get_report_jobs)]) -> ReportJob:
    """Read the status and, when ready, the number of tasks by status."""
    return jobs.get(job_id)
