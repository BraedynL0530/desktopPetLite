import hmac
import json
import logging
import os
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Optional

import requests

from core.config import (
    LINT_PROJECTS_ROOT,
    NONCODING_REPLY_WEBHOOK_TOKEN,
    NONCODING_REPLY_WEBHOOK_URL,
    WEBHOOK_HOST,
    WEBHOOK_PORT,
    WEBHOOK_TOKEN,
)
from core.prompt_config import load_prompts, render_prompt
from core.projects import ProjectRegistry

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
        workspace_root: str = "",
    ):
        if not token:
            raise ValueError("WEBHOOK_TOKEN is required to enable the instruction webhook.")
        self.llm_client = llm_client
        self.token = token
        self.reply_url = reply_url.strip()
        self.reply_token = reply_token
        self.on_instruction = on_instruction
        self.workspace_root = workspace_root
        self.projects = (
            ProjectRegistry(workspace_root, LINT_PROJECTS_ROOT)
            if workspace_root else None
        )
        self._job_lock = threading.Lock()
        self._jobs_lock = threading.Lock()
        self._jobs = {}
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
                if self.path == "/health":
                    self._respond(200, {"status": "ok"})
                    return
                if self.path.startswith("/jobs/"):
                    if not self._authorized():
                        self._respond(401, {"error": "unauthorized"})
                        return
                    job_id = self.path.removeprefix("/jobs/")
                    job = service._get_job(job_id)
                    self._respond(404 if job.get("error") else 200, job)
                    return
                else:
                    self._respond(404, {"error": "not found"})

            def do_POST(self):
                if self.path not in {"/instruction", "/chat", "/projects"}:
                    self._respond(404, {"error": "not found"})
                    return
                if not self._authorized():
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
                if not isinstance(payload, dict):
                    self._respond(400, {"error": "request body must be a JSON object"})
                    return
                if self.path == "/projects":
                    self._create_project(payload)
                    return
                instruction = payload.get("instruction")
                if not isinstance(instruction, str) or not instruction.strip():
                    self._respond(400, {"error": "instruction must be a non-empty string"})
                    return
                instruction = instruction.strip()
                if len(instruction) > MAX_INSTRUCTION_CHARS:
                    self._respond(413, {"error": "instruction is too long"})
                    return
                project_name = payload.get("project")
                if project_name is not None and not isinstance(project_name, str):
                    self._respond(400, {"error": "project must be a project name"})
                    return
                try:
                    workspace_root = service._resolve_workspace(project_name)
                except (FileNotFoundError, ValueError) as exc:
                    self._respond(400, {"error": str(exc)})
                    return

                if not service._job_lock.acquire(blocking=False):
                    self._respond(409, {"error": "another instruction is already running"})
                    return
                job_id = uuid.uuid4().hex
                service._set_job(job_id, {
                    "job_id": job_id,
                    "status": "queued",
                    "kind": "chat" if self.path == "/chat" else "instruction",
                })
                try:
                    if service.on_instruction:
                        service.on_instruction(instruction)
                except Exception:
                    service._job_lock.release()
                    service._set_job(job_id, {
                        "job_id": job_id,
                        "status": "failed",
                        "error": "unable to queue instruction",
                    })
                    logger.exception("Unable to notify the instruction worker")
                    self._respond(500, {"error": "unable to queue instruction"})
                    return
                worker = threading.Thread(
                    target=service._run_instruction,
                    args=(job_id, instruction, self.path, workspace_root),
                    name="instruction-job",
                    daemon=True,
                )
                try:
                    worker.start()
                except RuntimeError:
                    service._job_lock.release()
                    service._set_job(job_id, {
                        "job_id": job_id,
                        "status": "failed",
                        "error": "unable to start instruction worker",
                    })
                    logger.exception("Unable to start the instruction worker")
                    self._respond(503, {"error": "unable to start instruction worker"})
                    return
                self._respond(202, {
                    "accepted": True,
                    "job_id": job_id,
                    "status_url": f"/jobs/{job_id}",
                })

            def _authorized(self):
                authorization = self.headers.get("Authorization", "")
                supplied_token = authorization.removeprefix("Bearer ").strip()
                return hmac.compare_digest(supplied_token, service.token)

            def _create_project(self, payload):
                if service.projects is None:
                    self._respond(503, {"error": "project creation is unavailable"})
                    return
                name = payload.get("name")
                if not isinstance(name, str):
                    self._respond(400, {"error": "name must be a project name"})
                    return
                try:
                    name = service.projects.validate_name(name)
                except ValueError as exc:
                    self._respond(400, {"error": str(exc)})
                    return
                if not service._job_lock.acquire(blocking=False):
                    self._respond(409, {"error": "another instruction is already running"})
                    return
                try:
                    project_path = service.projects.create(name)
                except FileExistsError as exc:
                    self._respond(409, {"error": str(exc)})
                except (OSError, ValueError) as exc:
                    self._respond(400, {"error": str(exc)})
                else:
                    self._respond(201, {
                        "name": name,
                        "project": os.path.basename(project_path),
                    })
                finally:
                    service._job_lock.release()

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

    def _resolve_workspace(self, project_name: Optional[str]) -> str:
        if project_name is not None:
            if self.projects is None:
                raise ValueError("Project selection is unavailable.")
            return self.projects.resolve(project_name)
        return self.workspace_root

    def _set_job(self, job_id: str, job: dict):
        with self._jobs_lock:
            self._jobs[job_id] = job
            while len(self._jobs) > 100:
                oldest_id = next(iter(self._jobs))
                del self._jobs[oldest_id]

    def _get_job(self, job_id: str) -> dict:
        with self._jobs_lock:
            job = self._jobs.get(job_id)
            if job is None:
                return {"error": "job not found"}
            return dict(job)

    def _run_instruction(
        self, job_id: str, instruction: str, route: str, workspace_root: str
    ):
        success = False
        try:
            self._set_job(job_id, {
                "job_id": job_id,
                "status": "running",
                "kind": "chat" if route == "/chat" else "instruction",
            })
            if route == "/chat":
                result = self.llm_client.ask_cat(instruction)
                success = not result.lower().startswith("error:")
            elif workspace_root:
                result = self.llm_client.run_multi_file_agent(
                    instruction, workspace_root=workspace_root
                )
                success = result.startswith("Success:")
            else:
                result = self.llm_client.run_multi_file_agent(instruction)
                success = result.startswith("Success:")
            if not success:
                logger.warning("Webhook instruction did not complete successfully: %s", result)
            self._set_job(job_id, {
                "job_id": job_id,
                "status": "completed" if success else "failed",
                "kind": "chat" if route == "/chat" else "instruction",
                "result": result,
            })
        except Exception:
            logger.exception("Webhook instruction failed")
            self._set_job(job_id, {
                "job_id": job_id,
                "status": "failed",
                "kind": "chat" if route == "/chat" else "instruction",
                "error": "instruction failed",
            })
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
