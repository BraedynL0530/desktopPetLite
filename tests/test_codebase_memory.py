import os
import sys
import tempfile
import unittest
from unittest.mock import patch

from core.codebase_memory import CodebaseMemoryMCP, find_codebase_memory_context


class TestCodebaseMemoryContext(unittest.TestCase):
    def test_search_result_paths_are_limited_to_candidate_files(self):
        with tempfile.TemporaryDirectory() as root:
            selected = os.path.join(root, "src", "agent.py")
            unrelated = os.path.join(root, "tests", "test_agent.py")
            results = "Found src/agent.py: run_task()"

            matches = CodebaseMemoryMCP.matching_paths(
                results, root, [selected, unrelated]
            )

        self.assertEqual(matches, {selected})

    def test_disabled_integration_keeps_default_context_fallback(self):
        self.assertEqual(
            find_codebase_memory_context("", "/project", "change code", []),
            set(),
        )

    def test_arguments_reject_unrecognized_required_tool_inputs(self):
        tool = {
            "inputSchema": {
                "properties": {"repo_path": {"type": "string"}},
                "required": ["repo_path", "authorization"],
            }
        }

        with self.assertRaises(ValueError):
            CodebaseMemoryMCP._arguments_for(tool, {"repo_path": "/project"})

    def test_stdio_client_indexes_and_searches_with_the_project_root(self):
        with tempfile.TemporaryDirectory() as root:
            server_path = os.path.join(root, "fake_mcp_server.py")
            with open(server_path, "w", encoding="utf-8") as handle:
                handle.write(
                    "import json, os, sys\n"
                    "for line in sys.stdin:\n"
                    "    request = json.loads(line)\n"
                    "    method = request['method']\n"
                    "    result = {}\n"
                    "    if method == 'tools/list':\n"
                    "        result = {'tools': [\n"
                    "            {'name': 'index_repository', 'inputSchema': "
                    "{'properties': {'repo_path': {}, 'project': {}}, "
                    "'required': ['repo_path']}},\n"
                    "            {'name': 'search_code', 'inputSchema': "
                    "{'properties': {'project': {}, 'pattern': {}, "
                    "'result_limit': {}, 'mode': {}}, "
                    "'required': ['project', 'pattern']}}]}\n"
                    "    elif method == 'tools/call':\n"
                    "        result = {'isError': True} if os.getenv('GEMINI_API_KEY') else "
                    "{'content': [{'type': 'text', 'text': 'src/app.py'}]}\n"
                    "    if 'id' in request:\n"
                    "        print(json.dumps({'jsonrpc': '2.0', "
                    "'id': request['id'], 'result': result}), flush=True)\n"
                )
            command = f"{sys.executable} {server_path}"
            candidates = [os.path.join(root, "src", "app.py")]

            with patch.dict(
                os.environ, {"GEMINI_API_KEY": "must-not-be-passed"}
            ):
                results = CodebaseMemoryMCP(command, root)
                try:
                    text = results.search("find app handler")
                finally:
                    results.close()

            self.assertEqual(text, "src/app.py")
            self.assertEqual(
                CodebaseMemoryMCP.matching_paths(text, root, candidates),
                {candidates[0]},
            )


if __name__ == "__main__":
    unittest.main()
