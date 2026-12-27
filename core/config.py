import os

def load_env():
    if os.path.exists(".env"):
        with open(".env", "r") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    os.environ.setdefault(k.strip(), v.strip())

load_env()

GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
CAT_NAME = os.getenv("CAT_NAME", "lint")
DEFAULT_MOOD = os.getenv("DEFAULT_MOOD", "annoyed")
OBSIDIAN_VAULT_PATH = os.getenv("OBSIDIAN_VAULT_PATH", "")
LOCK_FILE = ".lint_tui.lock"
PROMPTS_FILE = os.getenv("LINT_PROMPTS_FILE", "prompts.json")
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