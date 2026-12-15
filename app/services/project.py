from app.repositories.project import ProjectRepository


class ProjectService:
    def __init__(self, repository: ProjectRepository):
        self.repository = repository

    def list_projects(self) -> list[dict]:
        return [
            {"id": project.id, "name": project.name, "description": project.description}
            for project in self.repository.list_all()
        ]
