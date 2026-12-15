"""Create sample data for the stage 1 demonstration."""

from sqlalchemy import select

from app.database import SessionLocal
from app.models import Project, Task, User


def main():
    with SessionLocal.begin() as db:
        user = db.scalar(select(User).where(User.email == "demo@example.test"))
        if user is None:
            user = User(name="Demo Manager", email="demo@example.test", role="project_manager")
            db.add(user)
            db.flush()
        project = db.scalar(
            select(Project).where(Project.name == "Demo project", Project.manager_id == user.id)
        )
        if project is None:
            project = Project(
                name="Demo project", description="Stage 1 demonstration", manager=user
            )
            db.add(project)
            db.flush()
            db.add(Task(title="Initialize project", project=project, assignee=user))
    print("Demo data ready.")


if __name__ == "__main__":
    main()
