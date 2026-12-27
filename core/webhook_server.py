import hmac
import json
import logging
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Optional

import requests

from core.config import (
    NONCODING_REPLY_WEBHOOK_TOKEN,
    NONCODING_REPLY_WEBHOOK_URL,
    WEBHOOK_HOST,
    WEBHOOK_PORT,
    WEBHOOK_TOKEN,
)
from core.prompt_config import load_prompts, render_prompt

logger = logging.getLogger(__name__)
MAX_REQUEST_BYTES = 4096
MAX_INSTRUCTION_CHARS = 2000


class InstructionWebhook:
    def __init__(
        self,
        llm_client,
        host: str = WEBHOOK_HOST,
        port: int = WEBHOOK_PORT,
        token: str = WEBHOOK_TOKEN,
        reply_url: str = NONCODING_REPLY_WEBHOOK_URL,
        reply_token: str = NONCODING_REPLY_WEBHOOK_TOKEN,
        on_instruction=None,
    ):
        if not token:
            raise ValueError("WEBHOOK_TOKEN is required to enable the instruction webhook.")
        self.llm_client = llm_client
        self.token = token
        self.reply_url = reply_url.strip()
        self.reply_token = reply_token
        self.on_instruction = on_instruction
        self._job_lock = threading.Lock()
        self._server = ThreadingHTTPServer((host, port), self._handler_class())
        self._server.daemon_threads = True
        self._thread: Optional[threading.Thread] = None

    @property
    def address(self):
        return self._server.server_address

    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self._thread = threading.Thread(
            target=self._server.serve_forever,
            name="instruction-webhook",
            daemon=True,
        )
        self._thread.start()

    def close(self):
        self._server.shutdown()
        self._server.server_close()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2)

    def _handler_class(self):
        service = self

        class RequestHandler(BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path != "/health":
                    self._respond(404, {"error": "not found"})
                    return
                self._respond(200, {"status": "ok"})

            def do_POST(self):
                if self.path != "/instruction":
                    self._respond(404, {"error": "not found"})
                    return
                authorization = self.headers.get("Authorization", "")
                supplied_token = authorization.removeprefix("Bearer ").strip()
                if not hmac.compare_digest(supplied_token, service.token):
                    self._respond(401, {"error": "unauthorized"})
                    return

                try:
                    content_length = int(self.headers.get("Content-Length", "0"))
                except ValueError:
                    self._respond(400, {"error": "invalid content length"})
                    return
                if content_length <= 0 or content_length > MAX_REQUEST_BYTES:
                    self._respond(413, {"error": "request body too large or empty"})
                    return

                try:
                    payload = json.loads(self.rfile.read(content_length))
                except (UnicodeDecodeError, json.JSONDecodeError):
                    self._respond(400, {"error": "request body must be valid JSON"})
                    return
                instruction = payload.get("instruction") if isinstance(payload, dict) else None
                if not isinstance(instruction, str) or not instruction.strip():
                    self._respond(400, {"error": "instruction must be a non-empty string"})
                    return
                instruction = instruction.strip()
                if len(instruction) > MAX_INSTRUCTION_CHARS:
                    self._respond(413, {"error": "instruction is too long"})
                    return

                if not service._job_lock.acquire(blocking=False):
                    self._respond(409, {"error": "another instruction is already running"})
                    return
                if service.on_instruction:
                    service.on_instruction(instruction)
                worker = threading.Thread(
                    target=service._run_instruction,
                    args=(instruction,),
                    name="instruction-job",
                    daemon=True,
                )
                worker.start()
                self._respond(202, {"accepted": True})

            def _respond(self, status: int, payload: dict):
                body = json.dumps(payload).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, fmt, *args):
                logger.info("webhook: " + fmt, *args)

        return RequestHandler

    def _run_instruction(self, instruction: str):
        success = False
        try:
            result = self.llm_client.run_multi_file_agent(instruction)
            success = result.startswith("Success:")
            if not success:
                logger.warning("Webhook instruction did not complete successfully: %s", result)
        except Exception:
            logger.exception("Webhook instruction failed")
        finally:
            try:
                self._send_summary(success)
            finally:
                self._job_lock.release()

    def _send_summary(self, success: bool):
        if not self.reply_url:
            return
        prompts = load_prompts()
        summary = render_prompt(
            prompts["webhook_summary"],
            status="completed successfully" if success else "failed",
        )
        headers = {"Content-Type": "application/json"}
        if self.reply_token:
            headers["Authorization"] = f"Bearer {self.reply_token}"
        try:
            response = requests.post(
                self.reply_url,
                headers=headers,
                json={
                    "event": "instruction_completed",
                    "status": "success" if success else "failed",
                    "summary": summary,
                },
                timeout=5,
            )
            response.raise_for_status()
        except requests.RequestException:
            logger.exception("Unable to deliver the configured webhook summary")
