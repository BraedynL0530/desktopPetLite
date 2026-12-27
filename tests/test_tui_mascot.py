import io
import unittest
from unittest.mock import patch

from ui.tui_term import NativeTerminalTUI, SLEEPING_CAT_FRAMES


class TestTuiMascot(unittest.TestCase):
    def test_idle_animation_cycles_all_sleeping_frames(self):
        tui = NativeTerminalTUI.__new__(NativeTerminalTUI)
        tui.cat_bubble = "ready"
        tui.mascot_frame = 0
        output = io.StringIO()

        with patch("ui.tui_term.sys.stdout", output):
            with patch("ui.tui_term.time.sleep"):
                tui.play_sleeping_cat()

        rendered = output.getvalue()
        positions = [rendered.index(frame) for frame in SLEEPING_CAT_FRAMES]
        self.assertEqual(positions, sorted(positions))
        self.assertEqual(tui.mascot_frame, len(SLEEPING_CAT_FRAMES) - 1)

    def test_static_redraw_advances_to_the_next_frame(self):
        tui = NativeTerminalTUI.__new__(NativeTerminalTUI)
        tui.cat_bubble = "ready"
        tui.mascot_frame = 0

        with patch("ui.tui_term.sys.stdout", io.StringIO()):
            tui.repaint_static_pose()

        self.assertEqual(tui.mascot_frame, 1)


if __name__ == "__main__":
    unittest.main()
