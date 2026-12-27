import os
import tempfile
import unittest
from unittest.mock import patch

from core.llm_client import LintLLMClient
from core.test_runner import TestRunResult


class MockResponse:
    status_code = 200

    @staticmethod
    def json():
        return {
            "candidates": [
                {
                    "content": {
                        "parts": [
                            {
                                "text": (
                                    '{"app.py": "print(2)", '
                                    '"other.py": "print(3)", '
                                    '"src/features/ui/pet.py": "print(4)"}'
                                )
                            }
                        ]
                    }
                }
            ]
        }


class TestAgentContext(unittest.TestCase):
    def test_agent_context_excludes_secrets_and_generated_files(self):
        with tempfile.TemporaryDirectory() as workspace, tempfile.TemporaryDirectory() as memory:
            with open(os.path.join(workspace, "app.py"), "w", encoding="utf-8") as handle:
                handle.write("print(1)")
            with open(os.path.join(workspace, "other.py"), "w", encoding="utf-8") as handle:
                handle.write("print(0)")
            nested_dir = os.path.join(workspace, "src", "features", "ui")
            os.makedirs(nested_dir)
            with open(os.path.join(nested_dir, "pet.py"), "w", encoding="utf-8") as handle:
                handle.write("print(0)")
            with open(os.path.join(workspace, ".env"), "w", encoding="utf-8") as handle:
                handle.write("API_KEY=never-send-this")
            with open(
                os.path.join(workspace, "repomix-output.xml"), "w", encoding="utf-8"
            ) as handle:
                handle.write("generated-noise")

            captured = {}

            def fake_tests(root, timeout):
                with open(os.path.join(root, "app.py"), encoding="utf-8") as handle:
                    self.assertEqual(handle.read(), "print(2)")
                with open(os.path.join(root, "other.py"), encoding="utf-8") as handle:
                    self.assertEqual(handle.read(), "print(3)")
                with open(
                    os.path.join(root, "src", "features", "ui", "pet.py"),
                    encoding="utf-8",
                ) as handle:
                    self.assertEqual(handle.read(), "print(4)")
                return TestRunResult("passed", "Tests passed (1 test).")

            def fake_post(url, headers=None, json=None, timeout=0):
                captured["prompt"] = json["contents"][0]["parts"][0]["text"]
                return MockResponse()

            with patch.dict(
                os.environ,
                {
                    "LINT_WORKSPACE": workspace,
                    "LINT_MEMORY_FILE": os.path.join(memory, "memory.json"),
                },
            ):
                client = LintLLMClient()
                client.gemini_key = "test-key"
                with patch("core.llm_client.requests.post", side_effect=fake_post):
                    with patch(
                        "core.llm_client.run_workspace_tests", side_effect=fake_tests
                    ) as run_tests:
                        result = client.run_multi_file_agent("change one")
                        run_tests.assert_called_once()
                        self.assertEqual(run_tests.call_args.args[0], workspace)

            self.assertTrue(result.startswith("Success:"))
            self.assertIn("Tests passed (1 test).", result)
            self.assertIn("after all returned files", captured["prompt"])
            self.assertIn("app.py", captured["prompt"])
            self.assertNotIn("never-send-this", captured["prompt"])
            self.assertNotIn("generated-noise", captured["prompt"])
            with open(os.path.join(workspace, "app.py"), encoding="utf-8") as handle:
                self.assertEqual(handle.read(), "print(2)")
            with open(
                os.path.join(workspace, "src", "features", "ui", "pet.py"),
                encoding="utf-8",
            ) as handle:
                self.assertEqual(handle.read(), "print(4)")

    def test_agent_rejects_mutation_outside_workspace(self):
        with tempfile.TemporaryDirectory() as workspace, tempfile.TemporaryDirectory() as memory:
            with open(os.path.join(workspace, "app.py"), "w", encoding="utf-8") as handle:
                handle.write("print(1)")

            class OutsideResponse:
                status_code = 200

                @staticmethod
                def json():
                    return {
                        "candidates": [
                            {"content": {"parts": [{"text": '{"../escape.py": "bad"}'}]}}
                        ]
                    }

            with patch.dict(
                os.environ,
                {
                    "LINT_WORKSPACE": workspace,
                    "LINT_MEMORY_FILE": os.path.join(memory, "memory.json"),
                },
            ):
                client = LintLLMClient()
                client.gemini_key = "test-key"
                with patch(
                    "core.llm_client.requests.post", return_value=OutsideResponse()
                ):
                    result = client.run_multi_file_agent("write outside")

            self.assertIn("Refusing unsafe workspace path", result)


if __name__ == "__main__":
    unittest.main()
