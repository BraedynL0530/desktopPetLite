import os
import tempfile
import unittest

from core.security import is_sensitive_path, workspace_is_safe_for_codebase_mcp
from core.projects import ProjectRegistry
from core.workspace import resolve_workspace_path


class TestAgentFileSecurity(unittest.TestCase):
    def test_denies_secret_names_directories_and_key_material(self):
        for path in (
            ".env.local",
            "config/.ssh/id_ed25519",
            "id_rsa.pub",
            "authorized_keys.txt",
            "settings/api-token.json",
            "backup/private.pem",
            "System32/drivers/etc/hosts",
        ):
            with self.subTest(path=path):
                self.assertTrue(is_sensitive_path(path))

    def test_sensitive_directories_cannot_be_selected_as_workspace_roots(self):
        with tempfile.TemporaryDirectory() as root:
                sensitive_root = os.path.join(root, ".ssh")
                os.mkdir(sensitive_root)
                with self.assertRaises(ValueError):
                    ProjectRegistry(sensitive_root)

    def test_standard_mode_still_blocks_known_secret_files(self):
        self.assertTrue(is_sensitive_path("secrets.json", "standard"))
        self.assertFalse(is_sensitive_path("settings/custom-options.json", "standard"))

    def test_resolver_rejects_windows_drives_and_alternate_streams(self):
        with tempfile.TemporaryDirectory() as root:
            for path in (
                r"C:\Windows\win.ini",
                r"..\..\secret.txt",
                "notes.txt:secret",
                "NUL.txt",
                "safe.txt.",
            ):
                with self.subTest(path=path):
                    with self.assertRaises(ValueError):
                        resolve_workspace_path(root, path)

    def test_codebase_memory_is_skipped_when_sensitive_files_exist(self):
        with tempfile.TemporaryDirectory() as root:
            with open(os.path.join(root, ".env.local"), "w", encoding="utf-8") as handle:
                handle.write("not forwarded")
            self.assertFalse(workspace_is_safe_for_codebase_mcp(root))


if __name__ == "__main__":
    unittest.main()
