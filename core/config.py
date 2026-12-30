import os
import stat
import sys
import tempfile


MANAGED_SETTINGS = {
    "CAT_NAME",
    "DEFAULT_MOOD",
    "GROQ_API_KEY",
    "GEMINI_API_KEY",
    "OBSIDIAN_VAULT_PATH",
    "LINT_WORKSPACE",
    "LINT_PROJECTS_ROOT",
    "LINT_PROMPTS_FILE",
    "AGENT_MAX_CONTEXT_CHARS",
    "AGENT_SECURITY_MODE",
    "AGENT_RUN_TESTS",
    "AGENT_TEST_TIMEOUT_SECONDS",
    "WEBHOOK_HOST",
    "WEBHOOK_PORT",
    "WEBHOOK_TOKEN",
    "NONCODING_REPLY_WEBHOOK_URL",
    "NONCODING_REPLY_WEBHOOK_TOKEN",
    "CODEBASE_MEMORY_MCP_COMMAND",
}


def user_config_dir() -> str:
    if os.name == "nt":
        base = os.getenv("APPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Roaming")
    else:
        base = os.getenv("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, "desktopPetLite")


def env_file_path() -> str:
    configured = os.getenv("LINT_ENV_FILE")
    if configured:
        return os.path.abspath(os.path.expanduser(configured))
    if getattr(sys, "frozen", False):
        return os.path.join(user_config_dir(), ".env")
    local_env = os.path.abspath(".env")
    if os.path.isfile(local_env):
        return local_env
    return local_env


def load_env(path: str = ""):
    path = path or env_file_path()
    if os.path.lexists(path):
        details = os.lstat(path)
        if not stat.S_ISREG(details.st_mode) or details.st_nlink != 1:
            raise ValueError("The .env configuration must be a regular, unlinked file.")
        with open(path, "r", encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    os.environ.setdefault(k.strip(), v.strip())


def save_env_values(values: dict, path: str = ""):
    invalid = set(values) - MANAGED_SETTINGS
    if invalid:
        raise ValueError(f"Unsupported setting keys: {', '.join(sorted(invalid))}")
    if any("\n" in str(value) or "\r" in str(value) for value in values.values()):
        raise ValueError("Setting values cannot contain line breaks.")

    target = path or env_file_path()
    target = os.path.abspath(os.path.expanduser(target))
    os.makedirs(os.path.dirname(target), exist_ok=True)
    existing = []
    if os.path.exists(target):
        with open(target, "r", encoding="utf-8") as handle:
            existing = handle.readlines()

    remaining = dict(values)
    output = []
    for line in existing:
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and "=" in stripped:
            key = stripped.split("=", 1)[0].strip()
            if key in remaining:
                output.append(f"{key}={remaining.pop(key)}\n")
                continue
        output.append(line if line.endswith("\n") else line + "\n")
    output.extend(f"{key}={value}\n" for key, value in remaining.items())

    fd, temporary = tempfile.mkstemp(prefix=".desktopPetLite-", dir=os.path.dirname(target))
    try:
        if os.name != "nt":
            os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.writelines(output)
        os.replace(temporary, target)
    except Exception:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise

load_env()

GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
CAT_NAME = os.getenv("CAT_NAME", "lint")
DEFAULT_MOOD = os.getenv("DEFAULT_MOOD", "annoyed")
OBSIDIAN_VAULT_PATH = os.getenv("OBSIDIAN_VAULT_PATH", "")
LOCK_FILE = ".lint_tui.lock"
LOCK_FILE = os.getenv("LINT_LOCK_FILE", LOCK_FILE)
if getattr(sys, "frozen", False):
    PROMPTS_DEFAULT = os.path.join(getattr(sys, "_MEIPASS", os.getcwd()), "prompts.json")
else:
    PROMPTS_DEFAULT = "prompts.json"
PROMPTS_FILE = os.getenv("LINT_PROMPTS_FILE", PROMPTS_DEFAULT)
AGENT_MAX_CONTEXT_CHARS = int(os.getenv("AGENT_MAX_CONTEXT_CHARS", "30000"))
AGENT_RUN_TESTS = os.getenv("AGENT_RUN_TESTS", "true").strip().lower() in {
    "1", "true", "yes", "on",
}
AGENT_TEST_TIMEOUT_SECONDS = int(os.getenv("AGENT_TEST_TIMEOUT_SECONDS", "120"))
WEBHOOK_HOST = os.getenv("WEBHOOK_HOST", "127.0.0.1")
WEBHOOK_PORT = int(os.getenv("WEBHOOK_PORT", "8765"))
WEBHOOK_TOKEN = os.getenv("WEBHOOK_TOKEN", "")
NONCODING_REPLY_WEBHOOK_URL = os.getenv("NONCODING_REPLY_WEBHOOK_URL", "")
NONCODING_REPLY_WEBHOOK_TOKEN = os.getenv("NONCODING_REPLY_WEBHOOK_TOKEN", "")
CODEBASE_MEMORY_MCP_COMMAND = os.getenv("CODEBASE_MEMORY_MCP_COMMAND", "")
LINT_PROJECTS_ROOT = os.getenv("LINT_PROJECTS_ROOT", "")
AGENT_SECURITY_MODE = os.getenv("AGENT_SECURITY_MODE", "strict").strip().lower()
if AGENT_SECURITY_MODE not in {"strict", "standard"}:
    AGENT_SECURITY_MODE = "strict"