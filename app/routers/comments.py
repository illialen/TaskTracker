from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import select

from app.authorization import Permissions
from app.errors import problem_responses
from app.models import Comment
from app.routers.tasks import TaskId
from app.schemas import CommentRead, CommentWrite, ListParams
from app.services.transactions import commit

router = APIRouter(
    prefix="/tasks/{task_id}/comments", tags=["Comments"], responses=problem_responses(404, 422)
)


@router.get("", response_model=list[CommentRead])
def list_comments(task_id: TaskId, paging: Annotated[ListParams, Query()], access: Permissions):
    """List plain-text comments for a task the signed-in user can access."""
    access.require_task(task_id)
    query = (
        select(Comment)
        .where(Comment.task_id == task_id)
        .order_by(Comment.id)
        .offset(paging.offset)
        .limit(paging.limit)
    )
    return list(access.db.scalars(query))


@router.post("", response_model=CommentRead, status_code=201, responses=problem_responses(409))
def create_comment(task_id: TaskId, payload: CommentWrite, access: Permissions):
    """Comment on an accessible task. The author comes from the authenticated session."""
    access.require_task(task_id)
    item = Comment(task_id=task_id, author_id=access.user_id, text=payload.text)
    access.db.add(item)
    commit(access.db, "The comment conflicts with the current database state")
    return item
