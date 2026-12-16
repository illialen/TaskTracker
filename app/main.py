from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.database import get_db
from app.errors import install_error_handlers, problem_responses
from app.routers import attachments, projects, tasks, users

app = FastAPI(
    title="TaskTracker",
    version="0.3.0",
    description="Manage projects, tasks and task attachments. Errors use HTTP Problem Details.",
)
install_error_handlers(app)
app.include_router(projects.router)
app.include_router(tasks.router)
app.include_router(users.router)
app.include_router(attachments.router)


@app.get("/health", responses=problem_responses(503))
def health(db: Annotated[Session, Depends(get_db)]) -> dict[str, str]:
    """Check that the API can connect to its database."""
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError:
        raise HTTPException(status_code=503, detail="Database unavailable") from None
    return {"status": "ok", "database": "connected"}
