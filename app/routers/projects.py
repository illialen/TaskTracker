from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.repositories.project import ProjectRepository
from app.services.project import ProjectService

router = APIRouter(prefix="/projects", tags=["Projects"])


@router.get("")
def list_projects(db: Annotated[Session, Depends(get_db)]) -> list[dict]:
    return ProjectService(ProjectRepository(db)).list_projects()
