import os
import tempfile
import unittest
from unittest.mock import patch

from core.config import load_env, save_env_values


class TestConfig(unittest.TestCase):
    def test_existing_process_environment_takes_precedence_over_dotenv(self):
        key = "DESKTOP_PET_TEST_CONFIG"
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, ".env"), "w", encoding="utf-8") as handle:
                handle.write(f"{key}=file-value\n")
            original_cwd = os.getcwd()
            try:
                os.chdir(tmp)
                with patch.dict(os.environ, {key: "process-value"}):
                    load_env()
                    self.assertEqual(os.environ[key], "process-value")
            finally:
                os.chdir(original_cwd)

    def test_settings_save_preserves_other_values_and_restricts_file_permissions(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, ".env")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("# keep this comment\nOTHER_SETTING=value\n")

            save_env_values({"AGENT_SECURITY_MODE": "strict"}, path)

            with open(path, encoding="utf-8") as handle:
                content = handle.read()
            self.assertIn("# keep this comment", content)
            self.assertIn("OTHER_SETTING=value", content)
            self.assertIn("AGENT_SECURITY_MODE=strict", content)
            if os.name != "nt":
                self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)


if __name__ == "__main__":
    unittest.main()
