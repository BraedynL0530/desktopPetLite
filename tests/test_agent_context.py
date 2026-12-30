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
    def test_selected_managed_project_is_not_excluded_from_its_own_context(self):
        with tempfile.TemporaryDirectory() as workspace, tempfile.TemporaryDirectory() as memory:
            projects_root = os.path.join(workspace, "projects")
            project = os.path.join(projects_root, "selected")
            os.makedirs(project)
            app_path = os.path.join(project, "app.py")
            with open(app_path, "w", encoding="utf-8") as handle:
                handle.write("print(1)")

            class ProjectResponse:
                status_code = 200

                @staticmethod
                def json():
                    return {
                        "candidates": [{
                            "content": {
                                "parts": [{"text": '{"app.py": "print(2)"}'}]
                            }
                        }]
                    }

            captured = {}

            def fake_post(_url, headers=None, json=None, timeout=0):
                captured["prompt"] = json["contents"][0]["parts"][0]["text"]
                return ProjectResponse()

            with patch.dict(
                os.environ,
                {
                    "LINT_WORKSPACE": project,
                    "LINT_PROJECTS_ROOT": projects_root,
                    "LINT_MEMORY_FILE": os.path.join(memory, "memory.json"),
                },
            ):
                with patch("core.llm_client.LINT_PROJECTS_ROOT", projects_root):
                    client = LintLLMClient()
                    client.gemini_key = "test-key"
                    with patch("core.llm_client.requests.post", side_effect=fake_post):
                        with patch(
                            "core.llm_client.run_workspace_tests",
                            return_value=TestRunResult("passed", "Tests passed."),
                        ):
                            result = client.run_multi_file_agent(
                                "update this managed project", workspace_root=project
                            )

            self.assertTrue(result.startswith("Success:"))
            self.assertIn("PATH: app.py", captured["prompt"])
            with open(app_path, encoding="utf-8") as handle:
                self.assertEqual(handle.read(), "print(2)")

    def test_agent_refuses_to_send_or_modify_sensitive_project_files(self):
        with tempfile.TemporaryDirectory() as workspace, tempfile.TemporaryDirectory() as memory:
            with open(os.path.join(workspace, "app.py"), "w", encoding="utf-8") as handle:
                handle.write("print('safe')")
            with open(os.path.join(workspace, "secrets.json"), "w", encoding="utf-8") as handle:
                handle.write("must-not-be-sent")

            class SensitiveResponse:
                status_code = 200

                @staticmethod
                def json():
                    return {
                        "candidates": [{
                            "content": {
                                "parts": [{
                                    "text": '{"secrets.json": "changed"}'
                                }]
                            }
                        }]
                    }

            captured = {}

            def fake_post(_url, headers=None, json=None, timeout=0):
                captured["prompt"] = json["contents"][0]["parts"][0]["text"]
                return SensitiveResponse()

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
                    result = client.run_multi_file_agent("change the secrets file")

            self.assertIn("Refusing to modify a sensitive file", result)
            self.assertNotIn("must-not-be-sent", captured["prompt"])

    def test_agent_refuses_to_read_or_modify_hardlinked_files(self):
        with tempfile.TemporaryDirectory() as workspace, tempfile.TemporaryDirectory() as outside, tempfile.TemporaryDirectory() as memory:
            with open(os.path.join(workspace, "app.py"), "w", encoding="utf-8") as handle:
                handle.write("print('safe')")
            external_file = os.path.join(outside, "external.py")
            with open(external_file, "w", encoding="utf-8") as handle:
                handle.write("external-secret-content")
            try:
                os.link(external_file, os.path.join(workspace, "alias.py"))
            except OSError as exc:
                self.skipTest(f"Hard links are unavailable: {exc}")

            class LinkedResponse:
                status_code = 200

                @staticmethod
                def json():
                    return {
                        "candidates": [{
                            "content": {
                                "parts": [{
                                    "text": '{"alias.py": "changed"}'
                                }]
                            }
                        }]
                    }

            captured = {}

            def fake_post(_url, headers=None, json=None, timeout=0):
                captured["prompt"] = json["contents"][0]["parts"][0]["text"]
                return LinkedResponse()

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
                    result = client.run_multi_file_agent("change the alias")

            self.assertIn("linked or non-regular file", result)
            self.assertNotIn("external-secret-content", captured["prompt"])
            with open(external_file, encoding="utf-8") as handle:
                self.assertEqual(handle.read(), "external-secret-content")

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
            managed_project = os.path.join(workspace, "projects", "private")
            os.makedirs(managed_project)
            with open(os.path.join(managed_project, "secret.py"), "w", encoding="utf-8") as handle:
                handle.write("managed-project-secret")
            codebase_memory_dir = os.path.join(workspace, ".codebase-memory")
            os.makedirs(codebase_memory_dir)
            with open(
                os.path.join(codebase_memory_dir, "artifact.json"),
                "w",
                encoding="utf-8",
            ) as handle:
                handle.write("generated-index-data")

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
            self.assertNotIn("managed-project-secret", captured["prompt"])
            self.assertNotIn("generated-index-data", captured["prompt"])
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
