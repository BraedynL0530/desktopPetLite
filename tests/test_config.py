import os
import tempfile
import unittest
from unittest.mock import patch

from core.config import load_env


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


if __name__ == "__main__":
    unittest.main()
