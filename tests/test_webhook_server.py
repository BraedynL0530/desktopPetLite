import json
import os
import tempfile
import unittest
from threading import Event
from unittest.mock import patch

import requests

from core.webhook_server import InstructionWebhook


class FakeLLM:
    def __init__(self):
        self.started = Event()
        self.instructions = []

    def run_multi_file_agent(self, instruction):
        self.instructions.append(instruction)
        self.started.set()
        return "Success: Modified 1 codebase targets."

    def ask_cat(self, instruction):
        self.started.set()
        return f"reply: {instruction}"


class TestInstructionWebhook(unittest.TestCase):
    def test_requires_auth_and_accepts_instruction(self):
        client = FakeLLM()
        prompt_received = Event()
        webhook = InstructionWebhook(
            client,
            host="127.0.0.1",
            port=0,
            token="secret",
            on_instruction=lambda _instruction: prompt_received.set(),
        )
        webhook.start()
        base_url = f"http://127.0.0.1:{webhook.address[1]}"
        try:
            self.assertEqual(requests.get(base_url + "/health", timeout=2).status_code, 200)
            unauthorized = requests.post(
                base_url + "/instruction",
                json={"instruction": "change the app"},
                timeout=2,
            )
            self.assertEqual(unauthorized.status_code, 401)

            accepted = requests.post(
                base_url + "/instruction",
                headers={"Authorization": "Bearer secret"},
                json={"instruction": "change the app"},
                timeout=2,
            )
            self.assertEqual(accepted.status_code, 202)
            self.assertTrue(accepted.json()["accepted"])
            job_id = accepted.json()["job_id"]
            self.assertTrue(client.started.wait(2))
            self.assertTrue(prompt_received.wait(2))
            self.assertEqual(client.instructions, ["change the app"])
            job = requests.get(
                base_url + f"/jobs/{job_id}",
                headers={"Authorization": "Bearer secret"},
                timeout=2,
            ).json()
            self.assertEqual(job["status"], "completed")
            self.assertIn("Success:", job["result"])
        finally:
            webhook.close()

    def test_chat_webhook_returns_completed_reply_by_job_id(self):
        client = FakeLLM()
        webhook = InstructionWebhook(client, host="127.0.0.1", port=0, token="secret")
        webhook.start()
        base_url = f"http://127.0.0.1:{webhook.address[1]}"
        try:
            response = requests.post(
                base_url + "/chat",
                headers={"Authorization": "Bearer secret"},
                json={"instruction": "hello"},
                timeout=2,
            )
            self.assertEqual(response.status_code, 202)
            job_id = response.json()["job_id"]
            self.assertTrue(client.started.wait(2))
            for _ in range(20):
                job = requests.get(
                    base_url + f"/jobs/{job_id}",
                    headers={"Authorization": "Bearer secret"},
                    timeout=2,
                ).json()
                if job["status"] != "running" and job["status"] != "queued":
                    break
                Event().wait(0.02)
            self.assertEqual(job["status"], "completed")
            self.assertEqual(job["result"], "reply: hello")
        finally:
            webhook.close()

    def test_project_webhook_stays_inside_projects_root(self):
        with tempfile.TemporaryDirectory() as workspace:
            webhook = InstructionWebhook(
                FakeLLM(),
                host="127.0.0.1",
                port=0,
                token="secret",
                workspace_root=workspace,
            )
            webhook.start()
            base_url = f"http://127.0.0.1:{webhook.address[1]}"
            try:
                headers = {"Authorization": "Bearer secret"}
                created = requests.post(
                    base_url + "/projects",
                    headers=headers,
                    json={"name": "new-project"},
                    timeout=2,
                )
                self.assertEqual(created.status_code, 201)
                self.assertTrue(
                    os.path.isdir(os.path.join(workspace, "projects", "new-project"))
                )
                rejected = requests.post(
                    base_url + "/projects",
                    headers=headers,
                    json={"name": "../outside"},
                    timeout=2,
                )
                self.assertEqual(rejected.status_code, 400)
                self.assertFalse(os.path.exists(os.path.join(workspace, "outside")))
            finally:
                webhook.close()

    def test_rejects_invalid_instruction_body(self):
        webhook = InstructionWebhook(FakeLLM(), host="127.0.0.1", port=0, token="secret")
        webhook.start()
        try:
            response = requests.post(
                f"http://127.0.0.1:{webhook.address[1]}/instruction",
                headers={"Authorization": "Bearer secret"},
                data=json.dumps({"instruction": ""}),
                timeout=2,
            )
            self.assertEqual(response.status_code, 400)
        finally:
            webhook.close()

    def test_summary_callback_sends_only_status(self):
        webhook = InstructionWebhook(
            FakeLLM(),
            host="127.0.0.1",
            port=0,
            token="secret",
            reply_url="https://updates.example/webhook",
        )
        webhook.start()
        try:
            with patch("core.webhook_server.requests.post") as post:
                post.return_value.raise_for_status.return_value = None
                webhook._send_summary(True)
        finally:
            webhook.close()
        payload = post.call_args.kwargs["json"]
        self.assertEqual(payload["event"], "instruction_completed")
        self.assertNotIn("source", payload)
        self.assertIn("successfully", payload["summary"])


if __name__ == "__main__":
    unittest.main()
