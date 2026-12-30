import os
import tempfile
import unittest
from unittest.mock import patch

from core.test_runner import run_workspace_tests


class TestWorkspaceRunner(unittest.TestCase):
    def test_runs_one_complete_unittest_suite(self):
        with tempfile.TemporaryDirectory() as workspace:
            tests_dir = os.path.join(workspace, "tests")
            os.makedirs(tests_dir)
            with open(
                os.path.join(tests_dir, "test_sample.py"), "w", encoding="utf-8"
            ) as handle:
                handle.write(
                    "import os\n"
                    "import unittest\n"
                    "class SampleTest(unittest.TestCase):\n"
                    "    def test_passes(self):\n"
                    "        self.assertIsNone(os.getenv('GEMINI_API_KEY'))\n"
                    "        self.assertTrue(True)\n"
                )

            with patch.dict(
                os.environ, {"GEMINI_API_KEY": "test-secret"}
            ):
                result = run_workspace_tests(workspace, timeout_seconds=10)

        self.assertEqual(result.status, "passed")
        self.assertIn("1 test", result.summary)

    def test_skips_when_no_test_suite_exists(self):
        with tempfile.TemporaryDirectory() as workspace:
            result = run_workspace_tests(workspace)

        self.assertEqual(result.status, "skipped")


if __name__ == "__main__":
    unittest.main()
