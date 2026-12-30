import json
import logging
import os
import queue
import shlex
import subprocess
import threading
import time
from typing import Dict, Iterable, Optional, Set

from core.security import sanitized_child_environment


logger = logging.getLogger(__name__)


class CodebaseMemoryMCP:
    """Optional stdio client for an installed codebase-memory-mcp server."""

    REQUEST_TIMEOUT_SECONDS = 45

    def __init__(self, command: str, project_root: str):
        self.command = shlex.split(command)
        if not self.command:
            raise ValueError("The codebase-memory-mcp command is empty.")
        self.project_root = os.path.realpath(project_root)
        self._responses = queue.Queue()
        self._request_id = 0
        env = sanitized_child_environment()
        env["CBM_ALLOWED_ROOT"] = self.project_root
        self._process = subprocess.Popen(
            self.command,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
            bufsize=1,
            env=env,
        )
        self._reader = threading.Thread(target=self._read_responses, daemon=True)
        self._reader.start()

    def close(self):
        if self._process.poll() is None:
            self._process.terminate()
            try:
                self._process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                self._process.kill()
                self._process.wait()
        self._reader.join(timeout=1)
        self._process.stdin.close()
        self._process.stdout.close()

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        self.close()

    def _read_responses(self):
        try:
            for line in self._process.stdout:
                try:
                    message = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if isinstance(message, dict) and "id" in message:
                    self._responses.put(message)
        except (OSError, ValueError):
            return

    def _request(self, method: str, params: Optional[dict] = None) -> dict:
        self._request_id += 1
        request_id = self._request_id
        message = {
            "jsonrpc": "2.0",
            "id": request_id,
            "method": method,
            "params": params or {},
        }
        self._process.stdin.write(json.dumps(message) + "\n")
        self._process.stdin.flush()
        deadline = time.monotonic() + self.REQUEST_TIMEOUT_SECONDS
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError(f"MCP request timed out: {method}")
            try:
                response = self._responses.get(timeout=min(remaining, 1))
            except queue.Empty:
                if self._process.poll() is not None:
                    raise RuntimeError(
                        f"MCP server exited with status {self._process.returncode}."
                    )
                continue
            if response.get("id") == request_id:
                if "error" in response:
                    raise RuntimeError(f"MCP request failed: {response['error']}")
                return response.get("result") or {}

    def _notify(self, method: str, params: Optional[dict] = None):
        message = {"jsonrpc": "2.0", "method": method, "params": params or {}}
        self._process.stdin.write(json.dumps(message) + "\n")
        self._process.stdin.flush()

    @staticmethod
    def _tool_name(tools: Iterable[dict], expected: str) -> Optional[dict]:
        for tool in tools:
            if tool.get("name", "").split("/")[-1] == expected:
                return tool
        return None

    def _call_tool(self, name: str, arguments: dict) -> dict:
        return self._request(
            "tools/call", {"name": name, "arguments": arguments}
        )

    @staticmethod
    def _output_text(result: dict) -> str:
        sections = []
        structured = result.get("structuredContent")
        if structured is not None:
            sections.append(json.dumps(structured, ensure_ascii=False))
        for item in result.get("content", []):
            if isinstance(item, dict) and isinstance(item.get("text"), str):
                sections.append(item["text"])
        return "\n".join(sections)

    @staticmethod
    def _arguments_for(tool: dict, candidates: Dict[str, object]) -> dict:
        schema = tool.get("inputSchema") or {}
        properties = schema.get("properties") or {}
        required = schema.get("required") or []
        arguments = {
            name: value for name, value in candidates.items() if name in properties
        }
        missing = [name for name in required if name not in arguments]
        if missing:
            raise ValueError(f"Unsupported required MCP arguments: {', '.join(missing)}")
        return arguments

    def search(self, instruction: str) -> str:
        self._request(
            "initialize",
            {
                "protocolVersion": "2024-11-05",
                "capabilities": {"tools": {}},
                "clientInfo": {"name": "desktopPetLite", "version": "1.0"},
            },
        )
        self._notify("notifications/initialized")
        listing = self._request("tools/list")
        tools = listing.get("tools") or []
        index_tool = self._tool_name(tools, "index_repository")
        search_tool = self._tool_name(tools, "search_code")
        if not index_tool or not search_tool:
            raise RuntimeError("The MCP server does not expose indexing and code search.")

        project_name = os.path.basename(self.project_root.rstrip(os.sep))
        index_args = self._arguments_for(
            index_tool,
            {
                "repo_path": self.project_root,
                "project": project_name,
                "project_name": project_name,
                "async": False,
                "persistence": False,
                "mode": "fast",
            },
        )
        indexed = self._call_tool(index_tool["name"], index_args)
        if indexed.get("isError"):
            raise RuntimeError(self._output_text(indexed) or "Project indexing failed.")

        search_args = self._arguments_for(
            search_tool,
            {
                "project": project_name,
                "pattern": instruction,
                "query": instruction,
                "result_limit": 12,
                "limit": 12,
                "max_output_tokens": 1800,
                "mode": "compact",
            },
        )
        result = self._call_tool(search_tool["name"], search_args)
        if result.get("isError"):
            raise RuntimeError(self._output_text(result) or "Code search failed.")
        return self._output_text(result)

    @staticmethod
    def matching_paths(search_results: str, project_root: str, candidates) -> Set[str]:
        matched = set()
        for path in candidates:
            relative = os.path.relpath(path, project_root).replace(os.sep, "/")
            if relative in search_results:
                matched.add(path)
        return matched


def find_codebase_memory_context(
    command: str, project_root: str, instruction: str, candidates
) -> Set[str]:
    if not command:
        return set()
    try:
        with CodebaseMemoryMCP(command, project_root) as client:
            results = client.search(instruction)
        return CodebaseMemoryMCP.matching_paths(results, project_root, candidates)
    except (
        OSError, RuntimeError, TimeoutError, ValueError, queue.Empty,
        subprocess.SubprocessError,
    ):
        logger.warning(
            "codebase-memory-mcp context lookup failed; using workspace file context",
            exc_info=True,
        )
        return set()
