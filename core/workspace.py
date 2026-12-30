import ntpath
import os
from pathlib import Path
from typing import Optional

from core.security import is_sensitive_path


PROJECT_MARKERS = ("pyproject.toml", "requirements.txt", "setup.py")
POSIX_SYSTEM_ROOTS = (
    "/bin", "/boot", "/dev", "/etc", "/lib", "/lib64", "/proc", "/sbin",
    "/opt", "/run", "/sys", "/usr", "/var",
)


def is_protected_system_path(path: str) -> bool:
    root = os.path.realpath(os.path.expanduser(path))
    if os.path.normcase(os.path.dirname(root)) == os.path.normcase(root):
        return True
    if os.name != "nt" and os.path.normcase(root) == os.path.normcase("/tmp"):
        return True
    home = os.path.realpath(os.path.expanduser("~"))
    if os.path.normcase(root) == os.path.normcase(home):
        return True
    if is_sensitive_path(root.replace(os.sep, "/"), "standard"):
        return True

    protected_roots = list(POSIX_SYSTEM_ROOTS) if os.name != "nt" else []
    for variable in (
        "SystemRoot", "windir", "ProgramFiles", "ProgramFiles(x86)",
        "ProgramData", "APPDATA", "LOCALAPPDATA",
    ):
        value = os.getenv(variable)
        if value:
            protected_roots.append(value)
    for protected in protected_roots:
        protected = os.path.realpath(os.path.expanduser(protected))
        try:
            if os.path.commonpath([protected, root]) == protected:
                return True
        except ValueError:
            continue
    return False


def find_project_root(start: str, explicit_root: Optional[str] = None) -> str:
    if explicit_root:
        root = os.path.realpath(os.path.expanduser(explicit_root))
        if not os.path.isdir(root):
            raise ValueError(f"Configured workspace root is not a directory: {root}")
        if is_protected_system_path(root):
            raise ValueError(f"Refusing a protected system directory as workspace: {root}")
        return root

    current = Path(start).expanduser().resolve()
    if current.is_file():
        current = current.parent
    candidates = (current, *current.parents)
    for candidate in candidates:
        if (candidate / ".git").exists():
            root = str(candidate)
            if is_protected_system_path(root):
                raise ValueError(f"Refusing a protected system directory as workspace: {root}")
            return root
    for candidate in candidates:
        if any((candidate / marker).exists() for marker in PROJECT_MARKERS):
            root = str(candidate)
            if is_protected_system_path(root):
                raise ValueError(f"Refusing a protected system directory as workspace: {root}")
            return root
    root = str(current)
    if is_protected_system_path(root):
        raise ValueError(f"Refusing a protected system directory as workspace: {root}")
    return root


def is_within_workspace(workspace_root: str, path: str) -> bool:
    root = os.path.realpath(workspace_root)
    target = os.path.realpath(path)
    try:
        return os.path.commonpath([root, target]) == root
    except ValueError:
        return False


def resolve_workspace_path(workspace_root: str, relative_path: str) -> str:
    normalized = relative_path.replace("\\", "/")
    drive, _ = ntpath.splitdrive(normalized)
    windows_devices = {"CLOCK$", "CON", "CONIN$", "CONOUT$", "PRN", "AUX", "NUL"}
    windows_devices.update(f"{prefix}{number}" for prefix in ("COM", "LPT") for number in range(1, 10))
    path_parts = normalized.split("/")
    reserved_device = any(
        part.rstrip(" .").split(".", 1)[0].upper() in windows_devices
        or part.endswith((" ", "."))
        for part in path_parts
    )
    if (
        not normalized
        or normalized.startswith("/")
        or drive
        or ":" in normalized
        or reserved_device
        or any(
            part in {"", ".", ".."} for part in path_parts
        )
    ):
        raise ValueError(f"Path must be relative to the project root: {relative_path}")
    target = os.path.join(workspace_root, *normalized.split("/"))
    if not is_within_workspace(workspace_root, target):
        raise ValueError(f"Path escapes the project root: {relative_path}")
    return os.path.realpath(target)
