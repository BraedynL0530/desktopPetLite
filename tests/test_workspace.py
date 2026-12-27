import os
import tempfile
import unittest

from core.workspace import find_project_root, resolve_workspace_path


class TestWorkspaceRoot(unittest.TestCase):
    def test_discovers_project_root_from_nested_directory(self):
        with tempfile.TemporaryDirectory() as root:
            os.mkdir(os.path.join(root, ".git"))
            nested = os.path.join(root, "src", "features", "tui")
            os.makedirs(nested)
            with open(os.path.join(nested, "requirements.txt"), "w", encoding="utf-8") as handle:
                handle.write("# nested package")

            self.assertEqual(find_project_root(nested), root)
            self.assertEqual(
                resolve_workspace_path(root, "src/features/tui/main.py"),
                os.path.join(root, "src", "features", "tui", "main.py"),
            )

    def test_explicit_root_is_a_hard_boundary(self):
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as outside:
            self.assertEqual(find_project_root(outside, root), root)
            with self.assertRaises(ValueError):
                resolve_workspace_path(root, "../outside.py")
            with self.assertRaises(ValueError):
                resolve_workspace_path(root, os.path.join(outside, "outside.py"))


if __name__ == "__main__":
    unittest.main()
