import json
import sys
from typing import Any, Dict

from core.obsidian_mcp import ObsidianMCP

SERVER_INFO = {"name": "desktop-pet-lite-obsidian", "version": "1.0.0"}
TOOLS = [
    {
        "name": "obsidian_list_notes",
        "description": "Search note names and contents in the configured Obsidian vault.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Text to search for."},
                "limit": {"type": "integer", "minimum": 1, "maximum": 50},
            },
            "required": ["query"],
        },
    },
    {
        "name": "obsidian_read_note",
        "description": "Read a Markdown note by vault-relative path.",
        "inputSchema": {
            "type": "object",
            "properties": {"path": {"type": "string"}},
            "required": ["path"],
        },
    },
    {
        "name": "obsidian_create_note",
        "description": "Create or replace a Markdown note at a vault-relative path.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "content": {"type": "string"},
            },
            "required": ["path", "content"],
        },
    },
    {
        "name": "obsidian_add_todo",
        "description": "Add a task to today's daily note.",
        "inputSchema": {
            "type": "object",
            "properties": {"item": {"type": "string"}},
            "required": ["item"],
        },
    },
]


class ObsidianMCPServer:
    def __init__(self, obsidian=None):
        self.obsidian = obsidian or ObsidianMCP()

    def handle(self, request: Dict[str, Any]) -> Dict[str, Any]:
        if not isinstance(request, dict) or request.get("jsonrpc") != "2.0":
            return self._error(None, -32600, "Invalid Request")
        method = request.get("method")
        request_id = request.get("id")
        if method == "notifications/initialized":
            return {}
        if method == "initialize":
            return self._result(
                request_id,
                {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {"tools": {"listChanged": False}},
                    "serverInfo": SERVER_INFO,
                },
            )
        if method == "ping":
            return self._result(request_id, {})
        if method == "tools/list":
            return self._result(request_id, {"tools": TOOLS})
        if method == "tools/call":
            params = request.get("params") or {}
            if not isinstance(params, dict):
                return self._error(request_id, -32602, "Tool parameters must be an object.")
            try:
                text = self._call_tool(params.get("name"), params.get("arguments") or {})
                return self._result(
                    request_id,
                    {"content": [{"type": "text", "text": text}], "isError": False},
                )
            except (OSError, TypeError, ValueError, KeyError) as exc:
                return self._result(
                    request_id,
                    {
                        "content": [{"type": "text", "text": str(exc)}],
                        "isError": True,
                    },
                )
        if request_id is None:
            return {}
        return self._error(request_id, -32601, f"Method not found: {method}")

    def _call_tool(self, name: str, arguments: Dict[str, Any]) -> str:
        if not isinstance(arguments, dict):
            raise ValueError("Tool arguments must be an object.")
        if name == "obsidian_list_notes":
            query = arguments.get("query")
            limit = arguments.get("limit", 20)
            if not isinstance(query, str) or not isinstance(limit, int):
                raise ValueError("Search query must be text and limit must be an integer.")
            notes = self.obsidian.search_notes(
                query, limit
            )
            return json.dumps(notes, ensure_ascii=False)
        if name == "obsidian_read_note":
            path = arguments.get("path")
            if not isinstance(path, str):
                raise ValueError("Note path must be text.")
            return self.obsidian.read_note(path)
        if name == "obsidian_create_note":
            path = arguments.get("path")
            content = arguments.get("content")
            if not isinstance(path, str) or not isinstance(content, str):
                raise ValueError("Note path and content must be text.")
            return self.obsidian.create_note(
                path, content
            )
        if name == "obsidian_add_todo":
            item = arguments.get("item")
            if not isinstance(item, str) or not item.strip() or len(item) > 1000:
                raise ValueError("Todo must be non-empty text of at most 1000 characters.")
            if self.obsidian.add_todo(item.strip()):
                return "Todo added to today's note."
            raise ValueError("Unable to add todo to today's note.")
        raise ValueError(f"Unknown Obsidian tool: {name}")

    @staticmethod
    def _result(request_id, result):
        if request_id is None:
            return {}
        return {"jsonrpc": "2.0", "id": request_id, "result": result}

    @staticmethod
    def _error(request_id, code, message):
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "error": {"code": code, "message": message},
        }

    def serve_stdio(self):
        for line in sys.stdin.buffer:
            if len(line) > 1024 * 1024:
                logger_message = "MCP request exceeds 1 MiB; skipped."
                print(logger_message, file=sys.stderr)
                continue
            try:
                request = json.loads(line)
                response = self.handle(request)
            except (UnicodeDecodeError, json.JSONDecodeError):
                response = self._error(None, -32700, "Parse error")
            if response:
                sys.stdout.write(json.dumps(response, ensure_ascii=False) + "\n")
                sys.stdout.flush()


def serve_stdio():
    ObsidianMCPServer().serve_stdio()
