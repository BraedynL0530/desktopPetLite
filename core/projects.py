import os
import re
from pathlib import Path

from core.workspace import is_protected_system_path, is_within_workspace


PROJECT_NAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")


class ProjectRegistry:
    def __init__(self, workspace_root: str, projects_root: str = ""):
        self.workspace_root = os.path.realpath(os.path.expanduser(workspace_root))
        if is_protected_system_path(self.workspace_root):
            raise ValueError("A protected system directory cannot be a project workspace.")
        configured_root = os.path.expanduser(projects_root)
        if not configured_root:
            configured_root = os.path.join(self.workspace_root, "projects")
        elif not os.path.isabs(configured_root):
            configured_root = os.path.join(self.workspace_root, configured_root)
        self.projects_root = os.path.realpath(configured_root)
        if (
            self.projects_root == self.workspace_root
            or not is_within_workspace(self.workspace_root, self.projects_root)
        ):
            raise ValueError("Projects root must stay inside the configured workspace.")

    @staticmethod
    def validate_name(name: str) -> str:
        normalized = (name or "").strip()
        if not PROJECT_NAME_PATTERN.fullmatch(normalized):
            raise ValueError(
                "Project name must be 1-64 letters, numbers, underscores, or hyphens."
            )
        return normalized

    def create(self, name: str) -> str:
        name = self.validate_name(name)
        os.makedirs(self.projects_root, exist_ok=True)
        project_path = os.path.join(self.projects_root, name)
        resolved_path = os.path.realpath(project_path)
        if resolved_path != project_path or not is_within_workspace(
            self.projects_root, resolved_path
        ):
            raise ValueError("Project path must be a real child of the projects directory.")
        if os.path.lexists(project_path):
            raise FileExistsError(f"Project already exists: {name}")

        os.mkdir(project_path)
        readme = Path(project_path) / "README.md"
        try:
            readme.write_text(f"# {name}\n\nNew project workspace.\n", encoding="utf-8")
        except OSError:
            os.rmdir(project_path)
            raise
        return project_path

    def resolve(self, name: str) -> str:
        name = self.validate_name(name)
        project_path = os.path.join(self.projects_root, name)
        resolved_path = os.path.realpath(project_path)
        if resolved_path != project_path or not is_within_workspace(
            self.projects_root, resolved_path
        ):
            raise ValueError("Project path must be a real child of the projects directory.")
        if not os.path.isdir(project_path):
            raise FileNotFoundError(f"Project does not exist: {name}")
        return project_path
