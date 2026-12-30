import os
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from core.config import (
    env_file_path,
    save_env_values,
)
from core.projects import ProjectRegistry
from core.workspace import find_project_root


def _read_saved_settings():
    values = {}
    path = env_file_path()
    if os.path.isfile(path):
        with open(path, "r", encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    key, value = line.split("=", 1)
                    values[key.strip()] = value.strip()
    return values


class SettingsWindow:
    def __init__(self, root):
        self.root = root
        self.root.title("desktopPetLite settings")
        self.root.geometry("620x580")
        self.root.minsize(560, 500)
        self.saved = _read_saved_settings()
        self.vars = {}
        self.secret_vars = {}
        self.clear_vars = {}
        self._build()

    def _build(self):
        outer = ttk.Frame(self.root, padding=16)
        outer.pack(fill="both", expand=True)
        canvas = tk.Canvas(outer, highlightthickness=0)
        scrollbar = ttk.Scrollbar(outer, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        frame = ttk.Frame(canvas)
        window = canvas.create_window((0, 0), window=frame, anchor="nw")
        frame.bind(
            "<Configure>",
            lambda _event: canvas.configure(scrollregion=canvas.bbox("all")),
        )
        canvas.bind(
            "<Configure>",
            lambda event: canvas.itemconfigure(window, width=event.width),
        )
        canvas.bind_all(
            "<MouseWheel>",
            lambda event: canvas.yview_scroll(int(-event.delta / 120), "units"),
        )
        canvas.bind_all(
            "<Button-4>",
            lambda _event: canvas.yview_scroll(-1, "units"),
        )
        canvas.bind_all(
            "<Button-5>",
            lambda _event: canvas.yview_scroll(1, "units"),
        )
        ttk.Label(
            frame,
            text="Settings are saved to your private .env configuration file.",
            wraplength=560,
        ).pack(anchor="w", pady=(0, 12))

        self._entry(frame, "Project workspace", "LINT_WORKSPACE", browse=True)
        self._entry(frame, "Projects folder (optional)", "LINT_PROJECTS_ROOT", browse=True)
        self._entry(frame, "Obsidian vault (optional)", "OBSIDIAN_VAULT_PATH", browse=True)

        ttk.Label(frame, text="Security strictness").pack(anchor="w", pady=(10, 0))
        mode = ttk.Combobox(frame, values=("strict", "standard"), state="readonly")
        mode_value = self.saved.get(
            "AGENT_SECURITY_MODE", os.getenv("AGENT_SECURITY_MODE", "strict")
        )
        mode.set(mode_value if mode_value in {"strict", "standard"} else "strict")
        mode.pack(fill="x", pady=(2, 0))
        self.vars["AGENT_SECURITY_MODE"] = mode
        ttk.Label(
            frame,
            text=(
                "Both modes keep the project boundary and block known secrets. "
                "Strict also blocks files whose names suggest passwords, tokens, "
                "credentials, or private keys."
            ),
            wraplength=560,
        ).pack(anchor="w", pady=(2, 8))

        self.test_var = tk.BooleanVar(
            value=self.saved.get("AGENT_RUN_TESTS", "true").lower()
            in {"1", "true", "yes", "on"}
        )
        ttk.Checkbutton(
            frame,
            text="Run project tests after agent changes",
            variable=self.test_var,
        ).pack(anchor="w")

        self._entry(frame, "Webhook bind address", "WEBHOOK_HOST", default="127.0.0.1")
        self._entry(frame, "Webhook port", "WEBHOOK_PORT", default="8765")
        self._entry(frame, "Codebase-memory MCP command (optional)", "CODEBASE_MEMORY_MCP_COMMAND")

        ttk.Label(frame, text="API keys and webhook tokens").pack(anchor="w", pady=(12, 0))
        for key, label in (
            ("GROQ_API_KEY", "Groq API key"),
            ("GEMINI_API_KEY", "Gemini API key"),
            ("WEBHOOK_TOKEN", "Webhook bearer token"),
            ("NONCODING_REPLY_WEBHOOK_TOKEN", "Reply webhook token"),
        ):
            row = ttk.Frame(frame)
            row.pack(fill="x", pady=2)
            ttk.Label(row, text=label, width=23).pack(side="left")
            value = tk.StringVar()
            self.secret_vars[key] = value
            ttk.Entry(row, textvariable=value, show="*").pack(
                side="left", fill="x", expand=True
            )
            configured = bool(self.saved.get(key) or os.getenv(key))
            ttk.Label(row, text="saved" if configured else "not set", width=8).pack(
                side="left", padx=(5, 0)
            )
            clear = tk.BooleanVar(value=False)
            self.clear_vars[key] = clear
            ttk.Checkbutton(row, text="clear", variable=clear).pack(side="left")
        ttk.Label(
            frame,
            text="Leave a secret blank to keep its current value. Secrets are never shown.",
        ).pack(anchor="w", pady=(2, 8))

        footer = ttk.Frame(self.root, padding=(16, 0, 16, 16))
        footer.pack(fill="x", side="bottom")
        ttk.Button(footer, text="Save", command=self._save).pack(side="right")
        ttk.Button(footer, text="Close", command=self.root.destroy).pack(
            side="right", padx=(0, 8)
        )

    def _entry(self, parent, label, key, browse=False, default=""):
        ttk.Label(parent, text=label).pack(anchor="w", pady=(5, 0))
        row = ttk.Frame(parent)
        row.pack(fill="x")
        value = tk.StringVar(value=self.saved.get(key, os.getenv(key, default)))
        self.vars[key] = value
        ttk.Entry(row, textvariable=value).pack(side="left", fill="x", expand=True)
        if browse:
            ttk.Button(
                row,
                text="Browse",
                command=lambda: self._browse(value),
            ).pack(side="left", padx=(5, 0))

    @staticmethod
    def _browse(variable):
        selected = filedialog.askdirectory(initialdir=variable.get() or os.path.expanduser("~"))
        if selected:
            variable.set(selected)

    def _save(self):
        values = {
            key: value.get().strip()
            for key, value in self.vars.items()
        }
        values["AGENT_RUN_TESTS"] = "true" if self.test_var.get() else "false"
        workspace = values.get("LINT_WORKSPACE", "")
        projects_root = values.get("LINT_PROJECTS_ROOT", "")
        if workspace and not os.path.isdir(os.path.expanduser(workspace)):
            messagebox.showerror(
                "Invalid workspace",
                "Choose an existing project directory for LINT_WORKSPACE.",
                parent=self.root,
            )
            return
        if projects_root:
            try:
                project_workspace = workspace or find_project_root(os.getcwd())
                ProjectRegistry(project_workspace, projects_root)
            except ValueError as exc:
                messagebox.showerror(
                    "Invalid projects folder", str(exc), parent=self.root
                )
                return
        for key, variable in self.secret_vars.items():
            if variable.get():
                values[key] = variable.get()
            elif self.clear_vars[key].get():
                values[key] = ""
        try:
            save_env_values(values)
        except (OSError, ValueError) as exc:
            messagebox.showerror("Could not save settings", str(exc), parent=self.root)
            return
        messagebox.showinfo(
            "Settings saved",
            f"Saved securely to:\n{env_file_path()}\n\nRestart desktopPetLite to apply changes.",
            parent=self.root,
        )


def main():
    root = tk.Tk()
    SettingsWindow(root)
    root.mainloop()


if __name__ == "__main__":
    main()
