from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.errors import problem_responses
from app.models import User
from app.schemas import ListParams, UserRead

router = APIRouter(prefix="/users", tags=["Users"], responses=problem_responses(422))


@router.get("", response_model=list[UserRead])
def list_users(params: Annotated[ListParams, Query()], db: Annotated[Session, Depends(get_db)]):
    """List users and their roles to obtain manager or assignee IDs."""
    query = select(User).order_by(User.id).offset(params.offset).limit(params.limit)
    return list(db.scalars(query))
