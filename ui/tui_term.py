import os
import queue
import random
import shlex
import sys
import time
from concurrent.futures import ThreadPoolExecutor
import psutil
try:
    import curses
except ImportError:
    curses = None

from core.config import LOCK_FILE, CAT_NAME, LINT_PROJECTS_ROOT, WEBHOOK_TOKEN
from core.personality import PersonalityEngine
from core.shell_engine import PersistentShell
from core.llm_client import LintLLMClient
from core.obsidian_mcp import ObsidianMCP
from core.webhook_server import InstructionWebhook
from core.pi_agent import PiDevBridge
from core.media import open_video
from core.projects import ProjectRegistry
from core.test_runner import run_workspace_tests
from core.workspace import find_project_root


SLEEPING_CAT_FRAMES = (
    r"""      |\      _,,,---,,_
ZZZzz /,`.-'`'    -.  ;-;;,_
     |,4-  ) )-,_. ,\ (  `'-'
    '---''(_/--'  `-'\_)""",
    r"""      |\      _,,,---,,_      _
ZZZzz /,`.-'`'    -.  ;-;;,__/ )
     |,4-  ) )-,_. ,\ (  `'--'
    '---''(_/--'  `-'\_)""",
    r"""      |\      _,,,---,,_
ZZZzz /,`.-'`'    -.  ;-;;,_
     |,4-  ) )-,_. ,\ (  `'--.
    '---''(_/--'  `-'\_)    \_)""",
)


class NativeTerminalTUI:
    def __init__(self):
        target_dir = os.getenv("LINT_WORKSPACE", os.getcwd())
        self.workspace_root = find_project_root(target_dir)
        os.environ["LINT_WORKSPACE"] = self.workspace_root
        self.projects = ProjectRegistry(self.workspace_root, LINT_PROJECTS_ROOT)
        self.prompt_events = queue.Queue()
        self.background_executor = ThreadPoolExecutor(
            max_workers=1, thread_name_prefix="tui-task"
        )
        self.background_jobs = []
        self.background_status = "No background work."
        self.last_background_result = ""
        self.interactive = False
        self.personality = PersonalityEngine()
        self.shell = PersistentShell(tui_callback=self.async_passive_lint_print)
        self.llm = LintLLMClient()
        self.obsidian = ObsidianMCP()
        self.webhook = (
            InstructionWebhook(
                self.llm,
                on_instruction=lambda _instruction: self.prompt_events.put("prompt"),
                workspace_root=self.workspace_root,
            )
            if WEBHOOK_TOKEN
            else None
        )
        self.mascot_frame = 0

        self.cat_bubble = "sleeping lightly. type a command when ready."
        self.task_count = "4/5"
        self.bridge = PiDevBridge(workspace_root=self.workspace_root)


    def acquire_lock(self):
        with open(LOCK_FILE, "w") as f:
            f.write(str(os.getpid()))

    def release_lock(self):
        if os.path.exists(LOCK_FILE):
            os.remove(LOCK_FILE)

    def async_passive_lint_print(self, lint_tip: str):
        self.cat_bubble = lint_tip
        if self.interactive:
            return
        sys.stdout.write("\033[s")
        sys.stdout.write("\033[7A\033[G")
        self._write_mascot(self.mascot_frame)
        sys.stdout.write("\033[u")
        sys.stdout.flush()

    def _write_mascot(self, frame_index: int):
        sys.stdout.write(SLEEPING_CAT_FRAMES[frame_index])
        sys.stdout.write(f"\n    ( {self.cat_bubble[:54].ljust(54)} )\n")

    def draw_static_box(self):
        if sys.stdout.isatty():
            sys.stdout.write("\033[2J\033[H")
        print("\n\n\n")
        print(f"  [ {CAT_NAME.capitalize()} ]---------------------------------------------------------------------+")
        print(
            f"  | CPU: --% | Tasks: {self.task_count} | Sync: {'CONNECTED' if self.obsidian.available else 'DISABLED'.ljust(9)} |"
        )
        print(f"  +-------------------------------------------------------------------------+")

    def play_sleeping_cat(self):
        for frame_index in range(len(SLEEPING_CAT_FRAMES)):
            sys.stdout.write("\033[7A\033[G")
            self._write_mascot(frame_index)
            sys.stdout.write("\033[2B")
            sys.stdout.flush()
            time.sleep(0.25)
        self.mascot_frame = len(SLEEPING_CAT_FRAMES) - 1

    def draw_live_dashboard(self):
        cpu = psutil.cpu_percent()
        sys.stdout.write("\033[3A\033[G")
        sys.stdout.write(
            f"  | CPU: {str(cpu).ljust(2)}% | Tasks: {self.task_count} | Sync: {'CONNECTED' if self.obsidian.available else 'DISABLED'.ljust(9)} |\n"
        )
        sys.stdout.write("\033[2B\033[G")
        sys.stdout.flush()

    def repaint_static_pose(self):
        sys.stdout.write("\033[7A\033[G")
        self._write_mascot(self.mascot_frame)
        sys.stdout.write("\033[2B")
        sys.stdout.flush()
        self.mascot_frame = (self.mascot_frame + 1) % len(SLEEPING_CAT_FRAMES)

    def _print_explain_storyboard(self, storyboard: dict):
        title = storyboard.get("title") or "explain"
        script = storyboard.get("script") or []
        frames = storyboard.get("frames") or []
        final_mermaid = storyboard.get("final_mermaid") or ""

        print(f"\n[{title}]")
        print("\nscript:")
        if script:
            for line in script:
                print(f"- {line}")
        else:
            print("- (empty)")

        if final_mermaid.strip():
            print("\nfinal mermaid:")
            print("```mermaid")
            print(final_mermaid.strip())
            print("```")

        if frames:
            print("\nwhiteboard frames:")
            for i, fr in enumerate(frames, start=1):
                cap = (fr.get("caption") or "").strip()
                mer = (fr.get("mermaid") or "").strip()
                print(f"\nframe {i}: {cap}")
                if mer:
                    print("```mermaid")
                    print(mer)
                    print("```")

    def run_loop(self):
        self.acquire_lock()
        if self.webhook:
            self.webhook.start()
        if curses is not None and sys.stdin.isatty() and sys.stdout.isatty():
            self.interactive = True
            try:
                curses.wrapper(self._interactive_loop)
            finally:
                self.interactive = False
                if self.webhook:
                    self.webhook.close()
                self.shell.close()
                self.background_executor.shutdown(wait=False, cancel_futures=True)
                self.release_lock()
            return

        self.draw_static_box()
        self.play_sleeping_cat()

        while True:
            self.draw_live_dashboard()
            print(" instructions: execute native commands, or query using context prompts.")
            print(" agentic sandbox loop:  sandbox <modification request>")
            print(" project controls: project create <name> | modify <project task>")
            print(" sandbox controls: sandbox accept | sandbox clear <confirmation phrase>")
            print(" memory controls: memory show | memory clear")
            print(" explain: explain <topic>   (forces gemini, writes note to obsidian summaries)")
            if self.webhook:
                host, port = self.webhook.address[:2]
                print(f" webhook edit: http://{host}:{port}/instruction (authenticated)")
                print(f" webhook chat: http://{host}:{port}/chat (poll /jobs/<job_id>)")
            print(" type 'exit' to cleanly return focus back to the desktop pet GUI panel.\n")

            try:
                user_input_raw = input("cat >>> ")
            except (KeyboardInterrupt, EOFError):
                break

            user_input = user_input_raw.replace("\xa0", " ").replace("\t", " ").strip()

            if not user_input:
                continue
            if user_input.lower() == "exit":
                print("good riddance")
                time.sleep(0.5)
                break

            clean_input = user_input
            if clean_input.lower().startswith("cat >>>"):
                clean_input = clean_input[7:].strip()
            elif clean_input.lower().startswith("cat>>>"):
                clean_input = clean_input[6:].strip()

            lower_cmd = clean_input.lower()

            # NEW: explain route (NOT agentic; safe)
            if lower_cmd.startswith("explain "):
                topic = clean_input[8:].strip()
                print("\n*marker squeak* ...")
                storyboard = self.llm.explain_storyboard(topic, extra_context="mode=explain")
                self._print_explain_storyboard(storyboard)
                # also: mirror that something happened
                self.cat_bubble = f"wrote explain note: {storyboard.get('note_slug', 'note')}"
                self.draw_static_box()
                self.repaint_static_pose()
                continue

            is_ai_task = (
                lower_cmd.startswith("sandbox")
                or lower_cmd.startswith("modify")
                or lower_cmd.startswith("project")
                or lower_cmd.startswith("obsidian")
                or lower_cmd.startswith("memory")
                or lower_cmd.startswith("cat ")
                or lower_cmd == "video"
                or lower_cmd.startswith("video ")
            )

            if is_ai_task:
                if lower_cmd == "video" or lower_cmd.startswith("video "):
                    target = clean_input[5:].strip()
                    if not self._confirm_console(
                        "Open a video from this project or a trusted video site?"
                    ):
                        self.cat_bubble = "Video launch cancelled."
                    else:
                        try:
                            self.cat_bubble = open_video(target, self.workspace_root)
                        except (OSError, RuntimeError, ValueError) as exc:
                            self.cat_bubble = f"Could not open video: {exc}"

                elif lower_cmd.startswith("modify"):
                    task = clean_input[6:].strip().lstrip(",").strip()
                    if not self._confirm_console(
                        "This may overwrite project files and run the project's tests. Continue?"
                    ):
                        self.cat_bubble = "Project task cancelled."
                        continue
                    print("\n[!] lint taking operational context control of directories...")
                    self.cat_bubble = self.llm.run_multi_file_agent(
                        task, workspace_root=self.workspace_root
                    )

                elif lower_cmd.startswith("project create "):
                    name = clean_input[len("project create "):].strip()
                    if not self._confirm_console(
                        f"Create and switch to project {name!r} under {self.projects.projects_root}?"
                    ):
                        self.cat_bubble = "Project creation cancelled."
                        continue
                    try:
                        project_path = self._create_project(name)
                        self.cat_bubble = f"Created and selected project: {project_path}"
                    except (OSError, ValueError) as exc:
                        self.cat_bubble = f"Project creation failed: {exc}"

                elif lower_cmd.startswith("project"):
                    self.cat_bubble = "usage: project create <name>"

                elif lower_cmd.startswith("sandbox"):
                    task_instruction = clean_input[7:].strip().lstrip(",").strip()
                    lower_instruction = task_instruction.lower()

                    if lower_instruction == "accept":
                        if self._confirm_console(
                            "Apply pending sandbox changes to this project?"
                        ):
                            self.cat_bubble = self.bridge.sandbox_accept()
                        else:
                            self.cat_bubble = "Sandbox apply cancelled."

                    elif lower_instruction.startswith("clear"):
                        confirm_phrase = task_instruction[len("clear"):].strip()
                        self.cat_bubble = self.bridge.clear_remote_sandbox(confirm_phrase)


                    elif not task_instruction:
                        self.cat_bubble = "type what you want me to build and test inside the sandbox, dummy."
                    else:
                        print("\n[!] connecting via password credentials to remote pi sandbox...")
                        from core.pi_agent import PiDevBridge

                        bridge = PiDevBridge(workspace_root=self.workspace_root)
                        self.cat_bubble = bridge.run_agentic_sandbox(task_instruction, run_cmd="python3 launcher.py --help")

                elif lower_cmd.startswith("obsidian"):
                    task = clean_input[8:].strip()
                    if task.startswith("daily"):
                        if not self._confirm_console(
                            "Create or update today's Obsidian summary?"
                        ):
                            self.cat_bubble = "Obsidian summary cancelled."
                        else:
                            self.obsidian.get_today_note()
                            success = self.obsidian.create_daily_summary(self.llm)
                            self.cat_bubble = "*purrs* daily log note pushed into vault." if success else "failed note compile."
                            self.llm.memory.add_entry("obsidian", "obsidian daily", self.cat_bubble)
                    else:
                        self.cat_bubble = "unknown obsidian command."

                elif lower_cmd.startswith("memory"):
                    memory_cmd = clean_input[6:].strip().lower()
                    if memory_cmd == "clear":
                        if self._confirm_console("Clear the local conversation memory?"):
                            self.cat_bubble = self.llm.memory_clear()
                        else:
                            self.cat_bubble = "Memory clear cancelled."
                    elif memory_cmd == "show":
                        self.cat_bubble = self.llm.memory_show()
                    else:
                        self.cat_bubble = "memory commands: memory show | memory clear"

                else:  # cat <prompt>
                    chat_query = clean_input[4:].strip()
                    print("*calculating metrics via groq*...")
                    self.cat_bubble = self.llm.ask_cat(chat_query, model_override="llama-3.3-70b-versatile")

                self.draw_static_box()
                self.repaint_static_pose()
                continue

            # normal shell
            if not self._confirm_console(
                "Shell commands can access files outside this project. Run it? (y/N): "
            ):
                self.cat_bubble = "Shell command cancelled."
                continue
            quick_check = self.personality.get_quick_reaction(user_input)
            if quick_check:
                self.cat_bubble = quick_check

            print(f"\nExecuting: {user_input}")
            out = self.shell.execute_command(user_input)
            print(out)

            input("\n[press enter to clear terminal context]")
            self.draw_static_box()
            self.repaint_static_pose()

        if self.webhook:
            self.webhook.close()
        self.shell.close()
        self.background_executor.shutdown(wait=False, cancel_futures=True)
        self.release_lock()

    @staticmethod
    def _confirm_console(message: str) -> bool:
        try:
            answer = input(f"\n[confirm] {message} ")
        except (EOFError, KeyboardInterrupt):
            return False
        return answer.strip().lower() in {"y", "yes"}

    def _create_project(self, name: str) -> str:
        project_path = self.projects.create(name)
        self.workspace_root = project_path
        os.environ["LINT_WORKSPACE"] = project_path
        self.shell.execute_command(f"cd {shlex.quote(project_path)}")
        self.bridge = PiDevBridge(workspace_root=project_path)
        return project_path

    def _interactive_loop(self, screen):
        curses.curs_set(0)
        screen.keypad(True)
        screen.timeout(200)
        actions = [
            "Project task (whole project)",
            "Create project",
            "Run project tests",
            "View last result",
            "Chat",
            "Explain a topic",
            "Run a shell command",
            "Open a video",
            "Obsidian daily summary",
            "Show memory",
            "Clear memory",
            "Quit",
        ]
        selected = 0
        next_flick = time.monotonic() + random.randint(3, 8)
        flick_frames = []
        status = "Select an action; Enter runs it, q quits."

        while True:
            self._poll_background_jobs()
            if self.background_jobs or self.last_background_result:
                status = self.background_status
            while True:
                try:
                    self.prompt_events.get_nowait()
                except queue.Empty:
                    break
                flick_frames = [1, 0, 2, 0]

            if flick_frames:
                self.mascot_frame = flick_frames.pop(0)
                next_flick = time.monotonic() + random.randint(3, 8)
            elif time.monotonic() >= next_flick:
                choices = [frame for frame in range(3) if frame != self.mascot_frame]
                self.mascot_frame = random.choice(choices)
                next_flick = time.monotonic() + random.randint(3, 8)

            self._draw_interactive_menu(screen, actions, selected, status)
            key = screen.getch()
            if key in (curses.KEY_UP, ord("k")):
                selected = (selected - 1) % len(actions)
            elif key in (curses.KEY_DOWN, ord("j")):
                selected = (selected + 1) % len(actions)
            elif key in (ord("q"), 27):
                return
            elif key in (curses.KEY_ENTER, 10, 13):
                action = actions[selected]
                if action == "Quit":
                    return
                if action == "Clear memory" and not self._confirm_clear_memory(screen):
                    status = "Memory clear cancelled."
                    continue
                if action in {
                    "Project task (whole project)",
                    "Create project",
                    "Run project tests",
                    "Run a shell command",
                    "Open a video",
                    "Obsidian daily summary",
                } and not self._confirm_risky_action(screen, action):
                    status = f"{action} cancelled."
                    continue
                if action == "View last result":
                    self._show_background_result(screen)
                    status = self.background_status
                    continue
                prompt = self._read_action_prompt(screen, action)
                if prompt is None:
                    status = "Cancelled."
                    continue
                if action == "Create project":
                    if self.background_jobs:
                        status = "Wait for queued project work before creating another project."
                        continue
                    try:
                        result = self._create_project(prompt)
                    except (OSError, ValueError) as exc:
                        result = f"Project creation failed: {exc}"
                    self.last_background_result = result
                    self.background_status = result
                    status = result
                    continue
                if action in {"Project task (whole project)", "Run project tests"}:
                    workspace_root = self.workspace_root
                    if action == "Project task (whole project)":
                        self._submit_background_action(
                            action,
                            lambda: self.llm.run_multi_file_agent(
                                prompt, workspace_root=workspace_root
                            ),
                        )
                    else:
                        self._submit_background_action(
                            action,
                            lambda: self._format_test_result(
                                run_workspace_tests(workspace_root)
                            ),
                        )
                    status = self.background_status
                    continue
                if action == "Chat":
                    self._submit_background_action(
                        action, lambda: self.llm.ask_cat(prompt)
                    )
                    status = self.background_status
                    continue
                if prompt:
                    status = "Prompt received; working..."
                    self._animate_prompt(screen, actions, selected, status)
                status = self._run_interactive_action(screen, action, prompt)
                next_flick = time.monotonic() + random.randint(3, 8)

    def _confirm_risky_action(self, screen, action):
        messages = {
            "Project task (whole project)": (
                "Agent may overwrite files and run project tests, limited to this project. "
                "Press y to continue."
            ),
            "Create project": (
                f"Create a new directory under {self.projects.projects_root}? "
                "Press y to continue."
            ),
            "Run project tests": (
                "Tests execute project code and may change files. Press y to run them."
            ),
            "Run a shell command": (
                "Shell commands can access files outside this project. Press y to run it."
            ),
            "Open a video": (
                "This opens a project video or a YouTube/Vimeo link. Press y to continue."
            ),
            "Obsidian daily summary": (
                "This can create or update a note in your Obsidian vault. Press y to continue."
            ),
        }
        height, width = screen.getmaxyx()
        row = max(0, height - 3)
        screen.move(row, 2)
        screen.clrtoeol()
        screen.addnstr(row, 2, messages[action], max(1, width - 4))
        screen.refresh()
        return screen.getch() in (ord("y"), ord("Y"))

    def _submit_background_action(self, label, action):
        future = self.background_executor.submit(action)
        self.background_jobs.append((label, future))
        self.background_status = f"Running or queued: {label}"

    def _poll_background_jobs(self):
        remaining = []
        for label, future in self.background_jobs:
            if not future.done():
                remaining.append((label, future))
                continue
            try:
                self.last_background_result = str(future.result())
            except Exception as exc:
                self.last_background_result = f"{label} failed: {exc}"
            self.background_status = f"Finished: {label}. Select View last result."
        self.background_jobs = remaining

    @staticmethod
    def _format_test_result(result):
        output = result.summary
        if result.details:
            output += f"\n{result.details}"
        return output

    def _show_background_result(self, screen):
        curses.def_prog_mode()
        curses.endwin()
        print(self.last_background_result or "No completed background result.")
        print("\nPress Enter to return to the menu.")
        try:
            input()
        except (EOFError, KeyboardInterrupt):
            pass
        curses.reset_prog_mode()
        curses.curs_set(0)
        screen.keypad(True)
        screen.timeout(200)
        screen.clear()

    def _draw_interactive_menu(self, screen, actions, selected, status):
        screen.erase()
        height, width = screen.getmaxyx()
        row = 0
        for line in SLEEPING_CAT_FRAMES[self.mascot_frame].splitlines():
            if row < height:
                screen.addnstr(row, 2, line, max(0, width - 4))
            row += 1
        row += 1
        if row < height:
            screen.addnstr(
                row, 2, f"{CAT_NAME} | project: {self.workspace_root}",
                max(0, width - 4),
            )
        row += 2
        for index, action in enumerate(actions):
            if row >= height - 3:
                break
            marker = " > " if index == selected else "   "
            if index == selected:
                screen.attron(curses.A_REVERSE)
            screen.addnstr(row, 2, marker + action, max(0, width - 4))
            if index == selected:
                screen.attroff(curses.A_REVERSE)
            row += 1
        if height >= 2:
            screen.addnstr(height - 2, 2, status, max(0, width - 4))
            screen.addnstr(
                height - 1, 2, "↑/↓ or j/k select  Enter run  q quit",
                max(0, width - 4),
            )
        screen.refresh()

    def _animate_prompt(self, screen, actions, selected, status):
        for frame in (1, 0, 2, 0):
            self.mascot_frame = frame
            self._draw_interactive_menu(screen, actions, selected, status)
            time.sleep(0.08)

    def _confirm_clear_memory(self, screen):
        height, width = screen.getmaxyx()
        row = max(0, height - 3)
        screen.move(row, 2)
        screen.clrtoeol()
        screen.addnstr(
            row, 2, "Clear local memory? Press y to confirm; any other key cancels.",
            max(1, width - 4),
        )
        screen.refresh()
        return screen.getch() in (ord("y"), ord("Y"))

    def _read_action_prompt(self, screen, action):
        prompts = {
            "Project task (whole project)": "Project task: ",
            "Create project": "Project name: ",
            "Open a video": "Project-relative path or YouTube/Vimeo HTTPS URL: ",
            "Chat": "Message: ",
            "Explain a topic": "Topic: ",
            "Run a shell command": "Shell command: ",
        }
        prompt = prompts.get(action)
        if prompt is None:
            return ""
        height, width = screen.getmaxyx()
        row = max(0, height - 3)
        screen.move(row, 2)
        screen.clrtoeol()
        screen.addstr(row, 2, prompt)
        screen.refresh()
        curses.echo()
        try:
            value = screen.getstr(
                row, min(2 + len(prompt), max(0, width - 1)), 2000
            )
        finally:
            curses.noecho()
        value = value.decode("utf-8", errors="replace").strip()
        return value or None

    def _run_interactive_action(self, screen, action, prompt):
        curses.def_prog_mode()
        curses.endwin()
        print()
        try:
            if action == "Project task (whole project)":
                print(self.llm.run_multi_file_agent(prompt))
            elif action == "Chat":
                print(self.llm.ask_cat(prompt))
            elif action == "Explain a topic":
                self._print_explain_storyboard(
                    self.llm.explain_storyboard(prompt, extra_context="mode=explain")
                )
            elif action == "Run a shell command":
                print(self.shell.execute_command(prompt))
            elif action == "Open a video":
                print(open_video(prompt, self.workspace_root))
            elif action == "Obsidian daily summary":
                success = self.obsidian.create_daily_summary(self.llm)
                print(
                    "Daily summary created."
                    if success else "Daily summary failed."
                )
            elif action == "Show memory":
                print(self.llm.memory_show())
            elif action == "Clear memory":
                print(self.llm.memory_clear())
        except Exception as exc:
            print(f"Action failed: {exc}")
        print("\nPress Enter to return to the menu.")
        try:
            input()
        except (EOFError, KeyboardInterrupt):
            pass
        curses.reset_prog_mode()
        curses.curs_set(0)
        screen.keypad(True)
        screen.timeout(200)
        screen.clear()
        return f"Finished: {action}"


if __name__ == "__main__":
    tui = NativeTerminalTUI()
    tui.run_loop()