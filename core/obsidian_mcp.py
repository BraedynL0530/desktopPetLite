import json

import re
from pathlib import Path

from datetime import datetime

from typing import Optional

from core.config import OBSIDIAN_VAULT_PATH

from core.prompt_config import load_prompts, render_prompt

class ObsidianMCP:

    def __init__(self, vault_path: str = None):

        p = vault_path if vault_path else OBSIDIAN_VAULT_PATH

        self.vault_path = Path(p) if p else None

        self.available = False

        if self.vault_path:
            self.vault_path.mkdir(parents=True, exist_ok=True)
            self.daily_dir = self.vault_path / "Daily"

            self.plans_dir = self.vault_path / "Plans"

            self.summaries_dir = self.vault_path / "Summaries"

            self.daily_dir.mkdir(parents=True, exist_ok=True)

            self.plans_dir.mkdir(parents=True, exist_ok=True)

            self.summaries_dir.mkdir(parents=True, exist_ok=True)

            self.available = True

    def _note_path(self, note_path: str) -> Path:
        if not self.available or not note_path:
            raise ValueError("Obsidian vault is not configured or note path is empty.")
        relative = Path(note_path)
        if (
            relative.is_absolute()
            or not relative.parts
            or any(part in {"", ".", "..", ".obsidian"} for part in relative.parts)
        ):
            raise ValueError("Note path must stay inside the vault and cannot target .obsidian.")
        if relative.suffix.lower() != ".md":
            relative = Path(f"{relative}.md")
        target = (self.vault_path / relative).resolve()
        try:
            target.relative_to(self.vault_path.resolve())
        except ValueError as exc:
            raise ValueError("Note path must stay inside the vault.") from exc
        return target

    def read_note(self, note_path: str) -> str:
        path = self._note_path(note_path)
        return path.read_text(encoding="utf-8")

    def create_note(self, note_path: str, content: str) -> str:
        path = self._note_path(note_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path.relative_to(self.vault_path).as_posix()

    def search_notes(self, query: str, limit: int = 20) -> list:
        if not self.available:
            raise ValueError("Obsidian vault is not configured.")
        if not isinstance(query, str) or not isinstance(limit, int):
            raise ValueError("Search query must be text and limit must be an integer.")
        if limit < 1:
            raise ValueError("Search limit must be at least one.")
        needle = query.strip().casefold()
        if not needle:
            raise ValueError("Search query cannot be empty.")
        matches = []
        for path in self.vault_path.rglob("*.md"):
            if ".obsidian" in path.parts or any(part.startswith(".") for part in path.relative_to(self.vault_path).parts):
                continue
            try:
                path.resolve().relative_to(self.vault_path.resolve())
            except ValueError:
                continue
            try:
                content = path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            if needle in path.stem.casefold() or needle in content.casefold():
                matches.append(path.relative_to(self.vault_path).as_posix())
                if len(matches) >= max(1, min(limit, 50)):
                    break
        return matches

    def get_today_note(self) -> Optional[str]:

        if not self.available: return None

        today = datetime.now().strftime("%Y-%m-%d")

        note_path = self.daily_dir / f"{today}.md"

        if note_path.exists(): return note_path.read_text()

        template = f"# {today}\n\n## Todo\n- \n\n## Done\n- \n\n## Notes\n- \n"

        try:

            note_path.write_text(template)

            return template

        except Exception: return None

    def add_todo(self, item: str) -> bool:

        if not self.available: return False

        try:

            today = datetime.now().strftime("%Y-%m-%d")

            note_path = self.daily_dir / f"{today}.md"

            content = note_path.read_text() if note_path.exists() else (self.get_today_note() or "")

            lines = content.split("\n")

            todo_idx = -1

            for i, line in enumerate(lines):

                if "## Todo" in line:

                    todo_idx = i

                    break

            if todo_idx >= 0:

                lines.insert(todo_idx + 1, f"- [ ] {item}")

                note_path.write_text("\n".join(lines))

                return True

            return False

        except Exception: return False

    def add_plan(self, plan_name: str, plan_content: str, graph_data: Optional[dict] = None) -> bool:

        if not self.available: return False

        try:

            timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

            plan_id = datetime.now().strftime("%Y%m%d_%H%M%S")

            safe_plan_name = re.sub(r"[^A-Za-z0-9_-]+", "_", plan_name).strip("_")[:80] or "plan"
            plan_file = self.plans_dir / f"{plan_id}_{safe_plan_name}.md"
            plan_text = f"# {plan_name}\n**Created**: {timestamp}\n\n## Plan\n{plan_content}\n\n## Status\n- [ ] Started\n- [ ] In Progress\n- [ ] Completed\n\n## Metadata\n- id: {plan_id}\n"

            if graph_data:

                plan_text += f"\n## Data\n```json\n{json.dumps(graph_data, indent=2)}\n```"

            plan_file.write_text(plan_text)

            return True

        except Exception: return False

    def create_daily_summary(self, llm_client, today_content: Optional[str] = None) -> bool:

        if not self.available: return False

        try:

            if not today_content: today_content = self.get_today_note() or ""

            today = datetime.now().strftime("%Y-%m-%d")

            summary_file = self.summaries_dir / f"{today}_summary.md"

            summary_prompt = render_prompt(
                load_prompts()["daily_summary"], daily_log=today_content
            )
            summary = llm_client.ask_cat(summary_prompt, model_override="llama-3.3-70b-versatile")

            summary_content = f"# Summary - {today}\n\n## Summary\n{summary}\n\n## Tomorrow\n- [ ] \n- [ ] \n- [ ] \n"

            summary_file.write_text(summary_content)

            return True

        except Exception:
            return False