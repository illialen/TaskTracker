from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Query
from sqlalchemy import func, select

from app.authorization import Permissions
from app.errors import problem_responses
from app.models import User
from app.schemas import MAX_ID, ListParams, RoleWrite, UserRead
from app.services.transactions import commit

router = APIRouter(prefix="/users", tags=["Users"], responses=problem_responses(422))


@router.get("", response_model=list[UserRead])
def list_users(
    params: Annotated[ListParams, Query()],
    access: Permissions,
):
    """List users and their roles to obtain manager or assignee IDs."""
    access.require_role("admin", "project_manager")
    query = select(User).order_by(User.id).offset(params.offset).limit(params.limit)
    return list(access.db.scalars(query))


@router.patch("/{user_id}/role", response_model=UserRead, responses=problem_responses(404, 409))
def change_role(
    user_id: Annotated[int, Path(gt=0, le=MAX_ID)],
    payload: RoleWrite,
    access: Permissions,
):
    """Change another user's role. Only an administrator may perform this operation."""
    access.require_role("admin")
    user = access.db.get(User, user_id)
    if user is None:
        raise HTTPException(404, "User not found")
    if user_id == access.user_id and payload.role != "admin":
        raise HTTPException(403, "An administrator cannot remove their own administrator role")
    if user.role == "admin" and payload.role != "admin":
        admin_count = access.db.scalar(select(func.count(User.id)).where(User.role == "admin"))
        if admin_count <= 1:
            raise HTTPException(409, "At least one administrator is required")
    user.role = payload.role
    commit(access.db, "The role could not be updated")
    return user
