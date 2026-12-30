# desktopPetLite

`desktopPetLite` is a personality-driven desktop companion that runs in two modes:

- **TUI mode** for terminal-first workflows, shell command execution, and agentic commands.
- **GUI mode** for a floating desktop pet rendered with PyQt5.

The project combines a persistent shell, an LLM-powered local editor, and an
optional legacy Raspberry Pi sandbox bridge.


## Project Layout

```text
desktopPetLite/
├── anim/                  # Optional pet sprites
├── core/                  # Runtime engines (shell, LLM, Obsidian, optional Pi bridge)
├── ui/                    # TUI and GUI entry components
├── launcher.py            # Main launcher (TUI default, GUI optional)
├── requirements.txt
└── readme.md
```

## Environment Setup

1. Install Python 3.10+ (Linux is supported).
2. Create and activate a virtual environment.
3. Install dependencies:

```bash
pip install -r requirements.txt
```

For the optional PyQt GUI, install its additional dependency set:

```bash
pip install -r requirements-gui.txt
```

4. Create `.env` from `ex.env` and populate required values:
   - `GROQ_API_KEY` and/or `GEMINI_API_KEY`
   - Optional values (`CAT_NAME`, `DEFAULT_MOOD`, `OBSIDIAN_VAULT_PATH`)
   - `WEBHOOK_TOKEN` to enable the incoming instruction endpoint
   - `NONCODING_REPLY_WEBHOOK_URL` to receive short completion summaries
   - `AGENT_SECURITY_MODE=strict` for conservative sensitive-name filtering

The standalone settings window is available with `python launcher.py --settings`
or `python settings_app.py`. It saves secrets without displaying them and uses
`~/.config/desktopPetLite/.env` on Linux or `%APPDATA%\desktopPetLite\.env` for
packaged apps; local Python development continues to use `.env` in the current
project directory. Settings take effect after restart.

The multi-file editor excludes environment files and hidden runtime data from model
context. Its source context is capped by `AGENT_MAX_CONTEXT_CHARS` (default 30,000
characters). Memory context is capped as well to avoid sending unnecessary history.
After applying a complete multi-file change, it runs the existing Python
`unittest` suite once (when code files changed and `tests/test*.py` files exist).
It does not run tests per file. Set `AGENT_RUN_TESTS=false` to disable this or
adjust `AGENT_TEST_TIMEOUT_SECONDS` (default 120, maximum 600). Test failures are
reported with a short output tail; generated changes remain available for review.
The editor and test runner use the current workspace/runtime; no Raspberry Pi
connection is involved. In Docker Compose, the repository is mounted at
`/workspace`, so edits persist on the host and tests execute in the container.
Edit `prompts.json` to change the chat, coding, test-guidance, daily-summary, or
webhook-summary prompts; set `LINT_PROMPTS_FILE` to use a different JSON file.

## Run Modes

### TUI Mode

```bash
python launcher.py
```

### Obsidian MCP (stdio)

The launcher can also run as an MCP server over standard input/output. Set
`OBSIDIAN_VAULT_PATH` in `.env`, then configure your MCP client to run
`python /path/to/desktopPetLite/launcher.py --mcp` with that environment value.
The server provides note search, read, create/replace, and daily todo tools. It
does not write MCP protocol output to stdout except for JSON-RPC responses.

On Linux, use a vault path such as `/home/you/Documents/Obsidian/MyVault`.

TUI supports:

- **Normal shell commands** (example: `git status`, `python -m pip list`)
- **Agentic commands** routed through built-in command prefixes
- **Safe video opening** with `video <project-relative-file>` or an HTTPS YouTube/Vimeo link
- **Optional legacy sandbox controls** for Raspberry Pi workflows

### GUI Mode

```bash
python launcher.py --gui
```

GUI mode requires a desktop session with display support and dependencies from
`requirements-gui.txt`.

## TUI Command Model

The TUI is keyboard-driven: use Up/Down (or `j`/`k`) to select a built-in
action and Enter to run it. `Project task (whole project)` accepts a natural
language request and lets the coding agent work across nested project
directories; output paths are project-root-relative and writes are blocked
outside the detected/configured root. The root is found from the repository
when launched in a subdirectory, or can be explicitly set with
`LINT_WORKSPACE`.
`Create project` makes and selects a project below `<workspace>/projects`
(or `LINT_PROJECTS_ROOT`, which must remain inside `LINT_WORKSPACE`). Project
tasks are confirmed and run asynchronously; you can submit more prompts or
tests while one is running, then choose `View last result`. Tests and shell
commands require confirmation. Manual shell commands run with your user
permissions and are not restricted to the project directory.
Agent context and mutations reject workspace escapes, Windows drive/UNC paths,
alternate data streams, linked files, and sensitive files such as `.env*`,
SSH/cloud credentials, private keys, certificates, and strict-mode filenames
containing secret/token/password hints. Filesystem roots, common operating
system directories, and sensitive configuration directories cannot be selected
as project roots. Secret-bearing environment variables are removed before tests
run. This does not sandbox arbitrary test code or user-confirmed shell commands
on the host.
The optional `video` command only accepts project-relative video files or
HTTPS YouTube/Vimeo links. It opens local files in the system's default player
or remote links in the browser; it does not install or invoke `yt-dlp`.
The sleeping-cat logo flicks its tail at randomized intervals while idle and
does a short up/neutral/down/neutral animation when a prompt arrives.

### Normal Commands

Any command that does not match an agent command prefix is executed in the persistent shell backend.

### Custom Commands

- `modify <instruction>`: run local multi-file LLM editing flow.
- `project create <name>`: create and switch to a new project workspace.
- `sandbox <instruction>`: run the optional Raspberry Pi sandbox agent loop (requires SSH setup).
- `sandbox accept`: apply pending `.sandbox_mutations.json` changes from Pi to the local project.
- `sandbox clear <confirmation phrase>`: clear remote sandbox workspace contents only when the confirmation phrase is exactly `confirm clear sandbox`.
- `obsidian daily`: run Obsidian daily summary flow.
- `memory show`: display shared memory summary/preview.
- `memory clear`: clear shared memory store.
- `cat <prompt>`: conversational LLM response.

## GUI Agent Controls

GUI mode now includes agent controls:

- `agent` button: run any agent command (`modify ...`, `sandbox ...`, `obsidian daily`, `memory clear/show`)
- `daily` button: quick `obsidian daily`
- `mem clr` button: quick `memory clear`

Long-running agent tasks in GUI run in worker threads so the UI remains responsive.

## Raspberry Pi Agentic Sandbox

This is an optional legacy feature; `modify` does not use it. It requires a
reachable Raspberry Pi, trusted SSH host key, and `PI_PASSWORD` in `.env`.
Use `modify <instruction>` for normal local/container-based coding and testing.

The Raspberry Pi bridge (`core/pi_agent.py`) runs an iterative workflow:

1. Upload project archive to `/home/pi/sandbox/workspace`.
2. Execute validation command(s) on Raspberry Pi.
3. Request structured edits from the agent.
4. Write remote mutations and store `.sandbox_mutations.json`.
5. Generate runtime `diff.md` report locally.

### `diff.md` Runtime Report

`diff.md` is generated during sandbox runs and is **not tracked** in git.  
The report includes:

- Task summary
- Human-readable rationale
- Commands executed/requested in sandbox
- JSON parse retry/recovery notes
- Unified diffs (`diff` format) for each changed file

### Acceptance Flow

Remote changes are applied locally only through explicit `sandbox accept`.  
Running `sandbox <instruction>` alone does not directly modify local files.

### SSH Host Key Requirement

Pi bridge connections use strict SSH host-key validation.  
Ensure the Raspberry Pi host key is trusted in local `known_hosts` before running sandbox commands.

## Safety Notes

- Sandbox cleanup requires an explicit confirmation phrase and hard-checks the cleanup path.
- Remote cleanup only targets `/home/pi/sandbox/workspace`.
- Local apply path checks reject writes that escape the repository root.
- Sensitive values (API keys/passwords) are loaded from `.env` and should never be committed.
- Docker Compose mounts the repository into the application container so edits and tests are not lost when the container exits.

## Docker Setup

Docker runs the TUI by default. Copy `ex.env` to `.env`; the Compose file also
works without `.env` for non-LLM use.

### Build and run on Linux

```bash
docker compose up --build
```

The configured vault directory is mounted at `/vault` in the container. By
default Compose uses `./vault`; set `OBSIDIAN_VAULT_PATH` in the shell or
Compose `.env` file to mount an existing Linux vault. The webhook port is
published on localhost by default.

The project directory is mounted at `/workspace`; use `modify <instruction>`
inside the TUI to make host-persistent edits and run the complete test suite
inside the container. Shell commands also start in `/workspace`.
When launched in a terminal, the selectable TUI menu is used; non-interactive
stdin keeps the plain command loop for scripts and containers.

To run the MCP server in Docker:
```bash
docker compose run --rm -i desktoppetlite python launcher.py --mcp
```

To enable the instruction webhook, set a strong `WEBHOOK_TOKEN` in `.env`. The
Compose service binds inside the container and publishes port 8765 on localhost;
set `WEBHOOK_BIND_ADDRESS=0.0.0.0` only when intentionally exposing it to your
network. Send `POST /instruction` with `Authorization: Bearer <token>` and JSON
`{"instruction":"..."}` to start an edit, or `POST /chat` with the same JSON
shape for a chat reply. Both return `202` with a `job_id`; poll the authenticated
`GET /jobs/<job_id>` endpoint for `queued`, `running`, `completed`, or `failed`
status and the final result. Only one job runs at a time. Create managed
workspaces with authenticated `POST /projects` and `{"name":"my-project"}`,
then pass `"project":"my-project"` to `/instruction` to constrain file changes
to that project. Job results are process-local and the newest 100 are retained.
If configured, `NONCODING_REPLY_WEBHOOK_URL` receives only a short completion
status and never source code or model output.

Agent file reads and writes stay within the selected workspace, and managed
projects cannot be created outside the configured workspace. This is a path
boundary, not an operating-system sandbox: project tests execute project code
with the app's permissions. Keep the webhook token private and bind the
webhook to localhost unless network access is intentional.

The Docker image runs as an unprivileged user with a read-only root filesystem,
dropped Linux capabilities, `no-new-privileges`, a bounded process count, and a
small no-exec `/tmp`. Only `/workspace` and the configured `/vault` are mounted
writable. Set `DESKTOPPET_UID` and `DESKTOPPET_GID` to the host account IDs when
the container needs to edit bind-mounted project files, for example:

```bash
DESKTOPPET_UID="$(id -u)" DESKTOPPET_GID="$(id -g)" docker compose up --build
```

The workspace mount remains writable so agent edits persist. Docker hardening
limits container privileges but does not make project test code safe to run
against files in a writable bind mount.

### Optional codebase-memory-mcp context

Install the `codebase-memory-mcp` executable separately, then set
`CODEBASE_MEMORY_MCP_COMMAND=codebase-memory-mcp` in `.env` to enable its local
stdio MCP server for project tasks. The agent indexes only the selected project
and uses its code search results to prioritize relevant files, reducing broad
source context when useful. `CBM_ALLOWED_ROOT` is set to the selected workspace
for the MCP subprocess. If the command is unavailable or search yields no
matching project files, the agent falls back to its normal bounded file context;
no MCP package is required for the rest of the app.

### Linux and Windows executables

The `Build desktop applications` GitHub Actions workflow creates platform-native
`desktopPetLite` (TUI) and `desktopPetLite-settings` executables for Linux and
Windows. Builds run on pull requests and version tags; their artifacts are
available from the workflow run for 14 days. The settings executable uses the
standard-library Tk interface and does not require Electron or PyQt.

The native Linux launcher defaults the webhook to `127.0.0.1`; set
`WEBHOOK_HOST=0.0.0.0` to intentionally accept connections from other devices.

## GUI in Docker (Limitations)

The default image is headless and intentionally omits PyQt. To build a GUI image,
install `requirements-gui.txt` instead of `requirements.txt` in the Dockerfile;
host display forwarding and platform-specific setup (X11/Wayland on Linux,
additional tooling on macOS/Windows) are still required. TUI/MCP mode is the
recommended default inside containers.

## IDE / Dev Container

A devcontainer configuration is included at `.devcontainer/devcontainer.json` for VS Code compatible environments.  
Open the repository in a devcontainer and run the same launcher commands from the integrated terminal.
