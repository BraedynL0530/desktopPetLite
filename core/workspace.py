import os
from pathlib import Path
from typing import Optional


PROJECT_MARKERS = ("pyproject.toml", "requirements.txt", "setup.py")


def find_project_root(start: str, explicit_root: Optional[str] = None) -> str:
    if explicit_root:
        root = os.path.realpath(os.path.expanduser(explicit_root))
        if not os.path.isdir(root):
            raise ValueError(f"Configured workspace root is not a directory: {root}")
        return root

    current = Path(start).expanduser().resolve()
    if current.is_file():
        current = current.parent
    candidates = (current, *current.parents)
    for candidate in candidates:
        if (candidate / ".git").exists():
            return str(candidate)
    for candidate in candidates:
        if any((candidate / marker).exists() for marker in PROJECT_MARKERS):
            return str(candidate)
    return str(current)


def is_within_workspace(workspace_root: str, path: str) -> bool:
    root = os.path.realpath(workspace_root)
    target = os.path.realpath(path)
    try:
        return os.path.commonpath([root, target]) == root
    except ValueError:
        return False


def resolve_workspace_path(workspace_root: str, relative_path: str) -> str:
    normalized = relative_path.replace("\\", "/")
    if not normalized or normalized.startswith("/") or any(
        part in {"", ".", ".."} for part in normalized.split("/")
    ):
        raise ValueError(f"Path must be relative to the project root: {relative_path}")
    target = os.path.join(workspace_root, *normalized.split("/"))
    if not is_within_workspace(workspace_root, target):
        raise ValueError(f"Path escapes the project root: {relative_path}")
    return os.path.realpath(target)
