import os
import tempfile
import unittest
from unittest.mock import patch

from core.media import open_video


class TestVideoOpen(unittest.TestCase):
    def test_local_video_is_opened_by_default_player_within_project(self):
        with tempfile.TemporaryDirectory() as root:
            video = os.path.join(root, "clip.mp4")
            with open(video, "wb") as handle:
                handle.write(b"video")
            with patch("core.media.sys.platform", "linux"), patch(
                "core.media.shutil.which", return_value="/usr/bin/xdg-open"
            ), patch("core.media.subprocess.Popen") as popen:
                result = open_video("clip.mp4", root)

        self.assertIn("clip.mp4", result)
        self.assertEqual(popen.call_args.args[0], ["/usr/bin/xdg-open", video])

    def test_outside_paths_and_untrusted_urls_are_rejected(self):
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as outside:
            video = os.path.join(outside, "clip.mp4")
            with open(video, "wb") as handle:
                handle.write(b"video")
            with self.assertRaises(ValueError):
                open_video(video, root)
            with self.assertRaises(ValueError):
                open_video("https://example.com/video", root)

    def test_trusted_https_video_url_opens_in_browser(self):
        with tempfile.TemporaryDirectory() as root:
            with patch("core.media.webbrowser.open", return_value=True) as browser:
                result = open_video("https://youtu.be/example", root)

        self.assertIn("browser", result)
        browser.assert_called_once_with("https://youtu.be/example")


if __name__ == "__main__":
    unittest.main()
