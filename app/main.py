from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from starlette.middleware.authentication import AuthenticationMiddleware

from app.authentication import JWTBackend, require_session
from app.config import settings
from app.database import SessionLocal, get_db
from app.errors import install_error_handlers, problem_responses
from app.routers import attachments, auth, holidays, projects, reports, tasks, users
from app.services.auth import AuthTokens
from app.services.holidays import HolidayCalendar
from app.services.reports import ReportJobs


def health(db: Annotated[Session, Depends(get_db)]) -> dict[str, str]:
    """Check that the API can connect to its database."""
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError:
        raise HTTPException(status_code=503, detail="Database unavailable") from None
    return {"status": "ok", "database": "connected"}


def create_app() -> FastAPI:
    dev = settings.app_env == "dev"
    application = FastAPI(
        title="TaskTracker",
        version="0.5.0",
        description="Manage projects, tasks, attachments, reports and sessions.",
        docs_url="/docs" if dev else None,
        redoc_url="/redoc" if dev else None,
        openapi_url="/openapi.json" if dev else None,
    )
    application.state.report_jobs = ReportJobs()
    application.state.holidays = HolidayCalendar(settings)
    application.state.auth_tokens = AuthTokens(settings)
    application.state.auth_session_factory = SessionLocal
    application.add_middleware(AuthenticationMiddleware, backend=JWTBackend())
    install_error_handlers(application)
    for router in (projects, tasks, users, attachments, reports):
        application.include_router(
            router.router, dependencies=[Depends(require_session)], responses=problem_responses(401)
        )
    application.include_router(auth.router)
    application.include_router(holidays.router)
    application.get("/health", responses=problem_responses(503))(health)
    return application


app = create_app()
