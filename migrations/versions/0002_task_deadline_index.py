"""Index tasks by project, status and deadline."""

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index(
        "ix_tasks_project_status_deadline", "tasks", ["project_id", "status", "deadline", "id"]
    )


def downgrade() -> None:
    op.drop_index("ix_tasks_project_status_deadline", table_name="tasks")
