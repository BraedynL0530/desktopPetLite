import unittest
from unittest.mock import patch

from ui.tui_term import NativeTerminalTUI, SLEEPING_CAT_FRAMES


class FakeScreen:
    def __init__(self):
        self.lines = []
        self.attributes = []
        self.snapshots = []
        self.keys = []

    def erase(self):
        self.lines = []

    def getmaxyx(self):
        return 30, 100

    def addnstr(self, row, column, value, limit):
        self.lines.append((row, column, value[:limit]))

    def attron(self, attribute):
        self.attributes.append(("on", attribute))

    def attroff(self, attribute):
        self.attributes.append(("off", attribute))

    def refresh(self):
        self.snapshots.append([line for _, _, line in self.lines])

    def getch(self):
        return self.keys.pop(0)

    def move(self, _row, _column):
        pass

    def clrtoeol(self):
        pass


class TestInteractiveTui(unittest.TestCase):
    def test_menu_shows_project_task_and_highlights_selection(self):
        tui = NativeTerminalTUI.__new__(NativeTerminalTUI)
        tui.mascot_frame = 0
        tui.workspace_root = "/project"
        screen = FakeScreen()
        actions = ["Project task (whole project)", "Chat", "Quit"]

        with patch("ui.tui_term.CAT_NAME", "lint"):
            tui._draw_interactive_menu(screen, actions, 0, "ready")

        rendered = [line for _, _, line in screen.lines]
        self.assertTrue(
            any("Project task (whole project)" in line for line in rendered)
        )
        self.assertTrue(any("project: /project" in line for line in rendered))
        self.assertEqual(len(screen.attributes), 2)

    def test_submitted_prompt_plays_up_neutral_down_neutral(self):
        tui = NativeTerminalTUI.__new__(NativeTerminalTUI)
        tui.mascot_frame = 0
        tui.workspace_root = "/project"
        screen = FakeScreen()
        actions = ["Project task (whole project)"]

        with patch("ui.tui_term.CAT_NAME", "lint"):
            with patch("ui.tui_term.time.sleep"):
                tui._animate_prompt(screen, actions, 0, "working...")

        rendered_frames = [
            next(line for line in snapshot if line.startswith("ZZZzz"))
            for snapshot in screen.snapshots
        ]
        self.assertEqual(
            rendered_frames,
            [
                SLEEPING_CAT_FRAMES[1].splitlines()[1],
                SLEEPING_CAT_FRAMES[0].splitlines()[1],
                SLEEPING_CAT_FRAMES[2].splitlines()[1],
                SLEEPING_CAT_FRAMES[0].splitlines()[1],
            ],
        )

    def test_risky_action_confirmation_requires_explicit_yes(self):
        tui = NativeTerminalTUI.__new__(NativeTerminalTUI)
        tui.projects = type("Projects", (), {"projects_root": "/project/projects"})()
        screen = FakeScreen()
        screen.keys = [ord("n"), ord("y")]

        self.assertFalse(tui._confirm_risky_action(screen, "Run project tests"))
        self.assertTrue(tui._confirm_risky_action(screen, "Run project tests"))


if __name__ == "__main__":
    unittest.main()
