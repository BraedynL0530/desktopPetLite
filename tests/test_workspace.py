import os
import tempfile
import unittest

from core.projects import ProjectRegistry
from core.workspace import (
    find_project_root,
    is_protected_system_path,
    resolve_workspace_path,
)


class TestWorkspaceRoot(unittest.TestCase):
    def test_filesystem_and_system_roots_are_not_workspaces(self):
        self.assertTrue(is_protected_system_path(os.path.abspath(os.sep)))
        if os.name != "nt":
            self.assertTrue(is_protected_system_path("/etc"))
            with self.assertRaises(ValueError):
                ProjectRegistry("/etc")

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

    def test_project_registry_creates_only_safe_children(self):
        with tempfile.TemporaryDirectory() as root:
            registry = ProjectRegistry(root)
            project = registry.create("safe-project")
            self.assertEqual(project, os.path.join(root, "projects", "safe-project"))
            self.assertTrue(os.path.isfile(os.path.join(project, "README.md")))
            with self.assertRaises(ValueError):
                registry.create("../outside")
            with self.assertRaises(ValueError):
                registry.resolve("../outside")

    def test_projects_root_cannot_escape_workspace(self):
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as outside:
            with self.assertRaises(ValueError):
                ProjectRegistry(root, outside)

    def test_project_symlink_cannot_select_another_directory(self):
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as outside:
            projects_root = os.path.join(root, "projects")
            os.makedirs(projects_root)
            try:
                os.symlink(outside, os.path.join(projects_root, "linked"))
            except OSError as exc:
                self.skipTest(f"Symlinks are unavailable: {exc}")
            registry = ProjectRegistry(root)

            with self.assertRaises(ValueError):
                registry.resolve("linked")


if __name__ == "__main__":
    unittest.main()
