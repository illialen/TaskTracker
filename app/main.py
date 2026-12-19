from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from starlette.middleware.authentication import AuthenticationMiddleware
from starlette.middleware.cors import CORSMiddleware
from starlette.middleware.httpsredirect import HTTPSRedirectMiddleware

from app.authentication import JWTBackend, require_session
from app.config import settings
from app.database import SessionLocal, get_db
from app.errors import install_error_handlers, problem_responses
from app.request_limits import RequestBodyLimit
from app.routers import (
    attachments,
    auth,
    comments,
    google_auth,
    holidays,
    projects,
    reports,
    tasks,
    users,
)
from app.security_headers import SecurityHeaders
from app.services.auth import AuthTokens
from app.services.google_oauth import GoogleOAuth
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
        version="0.7.0",
        description="Manage projects, tasks, attachments, reports and sessions.",
        docs_url="/docs" if dev else None,
        redoc_url="/redoc" if dev else None,
        openapi_url="/openapi.json" if dev else None,
    )
    application.state.report_jobs = ReportJobs()
    application.state.holidays = HolidayCalendar(settings)
    application.state.auth_tokens = AuthTokens(settings)
    application.state.auth_session_factory = SessionLocal
    application.state.google_oauth = GoogleOAuth(settings)
    application.add_middleware(AuthenticationMiddleware, backend=JWTBackend())
    application.add_middleware(RequestBodyLimit, max_bytes=settings.max_request_bytes)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
        expose_headers=["Location", "Content-Disposition"],
        max_age=600,
    )
    if settings.https_only:
        application.add_middleware(HTTPSRedirectMiddleware)
    application.add_middleware(SecurityHeaders, https_only=settings.https_only)
    install_error_handlers(application)
    for router in (projects, tasks, users, attachments, comments, reports):
        application.include_router(
            router.router,
            dependencies=[Depends(require_session)],
            responses=problem_responses(401, 403),
        )
    application.include_router(auth.router)
    application.include_router(google_auth.router)
    application.include_router(holidays.router)
    application.get("/health", responses=problem_responses(503))(health)
    return application


app = create_app()
