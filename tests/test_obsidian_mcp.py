import json
import tempfile
import unittest

from core.obsidian_mcp import ObsidianMCP
from core.obsidian_mcp_server import ObsidianMCPServer


class TestObsidianMCP(unittest.TestCase):
    def test_create_read_search_and_reject_vault_escape(self):
        with tempfile.TemporaryDirectory() as tmp:
            obsidian = ObsidianMCP(tmp)
            obsidian.create_note("Projects/example", "# Example\nMCP notes")

            self.assertIn("MCP notes", obsidian.read_note("Projects/example.md"))
            self.assertEqual(obsidian.search_notes("mcp"), ["Projects/example.md"])
            with self.assertRaises(ValueError):
                obsidian.create_note("../outside", "not in vault")

    def test_server_lists_tools_and_dispatches_calls(self):
        with tempfile.TemporaryDirectory() as tmp:
            server = ObsidianMCPServer(ObsidianMCP(tmp))

            listed = server.handle(
                {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
            )
            tool_names = [tool["name"] for tool in listed["result"]["tools"]]
            self.assertIn("obsidian_read_note", tool_names)

            response = server.handle(
                {
                    "jsonrpc": "2.0",
                    "id": 2,
                    "method": "tools/call",
                    "params": {
                        "name": "obsidian_create_note",
                        "arguments": {
                            "path": "Daily/today",
                            "content": "hello vault",
                        },
                    },
                }
            )
            self.assertFalse(response["result"]["isError"])
            self.assertEqual(
                server.obsidian.read_note("Daily/today"), "hello vault"
            )

    def test_mcp_response_is_json_serializable(self):
        server = ObsidianMCPServer()
        response = server.handle(
            {"jsonrpc": "2.0", "id": "init", "method": "initialize"}
        )
        self.assertEqual(response["result"]["protocolVersion"], "2024-11-05")
        json.dumps(response)


if __name__ == "__main__":
    unittest.main()
