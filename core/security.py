import os
import re
import stat


_SENSITIVE_DIRECTORIES = {
    ".aws",
    ".azure",
    ".config",
    ".gnupg",
    ".ssh",
    "certificates",
    "credential",
    "credentials",
    "keys",
    "passwords",
    "private",
    "private_keys",
    "secrets",
    "tokens",
}
_SYSTEM_DIRECTORIES = {
    "$recycle.bin",
    "boot",
    "dev",
    "etc",
    "proc",
    "program files",
    "program files (x86)",
    "programdata",
    "system32",
    "sys",
    "syswow64",
    "system volume information",
    "windows",
}
_SENSITIVE_NAMES = {
    ".dockerconfigjson",
    ".git-credentials",
    ".netrc",
    ".npmrc",
    ".pypirc",
    "authorized_keys",
    "credentials",
    "credentials.json",
    "id_dsa",
    "id_ecdsa",
    "id_ed25519",
    "id_rsa",
    "known_hosts",
    "secrets",
    "secrets.json",
}
_SENSITIVE_SUFFIXES = {
    ".cer",
    ".crt",
    ".jks",
    ".kdbx",
    ".keystore",
    ".key",
    ".pem",
    ".p12",
    ".pfx",
    ".ppk",
}
_STRICT_SENSITIVE_PATTERN = re.compile(
    r"(?:secret|credential|token|password|private[-_]?key|api[-_]?key)",
    re.IGNORECASE,
)
_SENSITIVE_ENV_MARKERS = (
    "KEY", "TOKEN", "PASSWORD", "SECRET", "CREDENTIAL", "AUTH",
)


def sanitized_child_environment():
    return {
        key: value
        for key, value in os.environ.items()
        if not any(marker in key.upper() for marker in _SENSITIVE_ENV_MARKERS)
        and key.upper() not in {
            "GIT_ASKPASS",
            "LINT_ENV_FILE",
            "LINT_MEMORY_FILE",
            "NONCODING_REPLY_WEBHOOK_URL",
            "OBSIDIAN_VAULT_PATH",
            "SSH_ASKPASS",
            "SSH_AUTH_SOCK",
        }
    }


def is_sensitive_path(relative_path: str, security_mode: str = "strict") -> bool:
    parts = relative_path.replace("\\", "/").split("/")
    lowered_parts = [part.lower() for part in parts]
    basename = lowered_parts[-1] if lowered_parts else ""

    if any(part in _SENSITIVE_DIRECTORIES or part in _SYSTEM_DIRECTORIES for part in lowered_parts):
        return True
    if (
        basename.startswith(".env")
        or basename in _SENSITIVE_NAMES
        or basename.split(".", 1)[0] in _SENSITIVE_NAMES
    ):
        return True
    if any(basename.endswith(suffix) for suffix in _SENSITIVE_SUFFIXES):
        return True
    if security_mode == "strict" and any(
        _STRICT_SENSITIVE_PATTERN.search(part) for part in lowered_parts
    ):
        return True
    return False


def workspace_is_safe_for_codebase_mcp(workspace_root: str) -> bool:
    for root, dirs, files in os.walk(workspace_root, followlinks=False):
        for name in dirs + files:
            path = os.path.join(root, name)
            relative = os.path.relpath(path, workspace_root)
            if is_sensitive_path(relative):
                return False
            try:
                details = os.lstat(path)
            except OSError:
                return False
            if stat.S_ISLNK(details.st_mode):
                return False
            if name in files and (
                not stat.S_ISREG(details.st_mode) or details.st_nlink != 1
            ):
                return False
    return True
