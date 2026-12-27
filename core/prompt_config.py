import json
from pathlib import Path
from typing import Dict

from core.config import PROMPTS_FILE


DEFAULT_PROMPTS = {
    "system": (
        "You are a concise, helpful coding assistant. Keep answers accurate, "
        "prefer practical solutions, and avoid repeating context."
    ),
    "coding": (
        "Apply the user's request to the provided project files. Return only a "
        "JSON object mapping relative file paths to complete file contents. "
        "Do not include markdown fences. Do not modify files that were not provided."
    ),
    "testing": (
        "When behavior changes, add or update focused tests in this same batch. "
        "Do not test file by file; the complete existing Python unittest suite "
        "runs once after all returned files are applied."
    ),
    "daily_summary": (
        "Summarize this daily work log in 2-3 brief bullets, then suggest up to "
        "3 concrete tasks for tomorrow. Be concise.\n\n{daily_log}"
    ),
    "webhook_summary": "Instruction {status}.",
}


def load_prompts(path: str = None) -> Dict[str, str]:
    prompt_path = Path(path or PROMPTS_FILE)
    if not prompt_path.is_file():
        return DEFAULT_PROMPTS.copy()

    try:
        with prompt_path.open("r", encoding="utf-8") as handle:
            configured = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Unable to load prompts from {prompt_path}: {exc}") from exc

    if not isinstance(configured, dict):
        raise ValueError(f"Prompt configuration must be a JSON object: {prompt_path}")

    prompts = DEFAULT_PROMPTS.copy()
    for key in prompts:
        value = configured.get(key, prompts[key])
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"Prompt '{key}' must be a non-empty string.")
        prompts[key] = value
    return prompts


def render_prompt(template: str, **values: str) -> str:
    for key, value in values.items():
        template = template.replace("{" + key + "}", value)
    return template
