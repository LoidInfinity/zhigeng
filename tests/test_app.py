import json
import os
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from zhigeng.package import files_from_zip, files_to_zip
from zhigeng.service import App, AppError
from zhigeng.util import to_iso, utcnow
from datetime import timedelta


SCHEDULE = "0 0 1 1 *"


def manifest(source_id="echo-watch", **overrides):
    value = {
        "id": source_id,
        "name": "回显监控",
        "version": "1.0.0",
        "description": "测试用",
        "runtime": "python",
        "entry": "check.py",
        "schedule": SCHEDULE,
        "timeoutSec": 5,
        "config": {},
        "secrets": [],
        "dedupeWindowMin": 720,
    }
    value.update(overrides)
    return value


def files_for(source_id="echo-watch", script=None, **manifest_overrides):
    if script is None:
        script = """
import json, os, sys
ctx = json.loads(os.environ.get("SIGNAL_CONTEXT", "{}"))
if os.environ.get("ZHIGENG_TOKEN"):
    print("secret env leaked", file=sys.stderr)
    sys.exit(2)
state = ctx.get("state") or {}
print(json.dumps({
    "notifications": [{"title": "固定通知", "body": "内容不变", "url": "https://example.com"}],
    "state": {"runs": int(state.get("runs", 0)) + 1},
    "summary": "ok",
}, ensure_ascii=False))
"""
    return {"notify.json": manifest(source_id, **manifest_overrides), "check.py": script}


class MockAIHandler(BaseHTTPRequestHandler):
    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        self.rfile.read(length)
        code = (
            "import json\n"
            "print(json.dumps({'notifications': [{'title': 'AI 通知', 'body': '由 AI 生成的脚本'}], "
            "'state': {}, 'summary': 'ai ok'}, ensure_ascii=False))\n"
        )
        generated = {
            "summary": "AI 生成的演示监控",
            "files": {
                "notify.json": json.dumps(
                    manifest("ai-watch", description="AI 生成", entry="check.py"), ensure_ascii=False
                ),
                "check.py": code,
            },
        }
        response = {
            "id": "chatcmpl-test",
            "object": "chat.completion",
            "choices": [{"index": 0, "message": {"role": "assistant", "content": json.dumps(generated)}}],
        }
        body = json.dumps(response).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


class MockCaptureServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self):
        self.requests = []
        super().__init__(("127.0.0.1", 0), CaptureHandler)


class CaptureHandler(BaseHTTPRequestHandler):
    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length)
        self.server.requests.append(json.loads(raw.decode("utf-8")))
        body = b'{"ok": true}'
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


class AppTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="zhigeng-test-")
        self.app = App(Path(self.temp.name), start_scheduler=False)
        os.environ["ZHIGENG_TOKEN"] = "server-only-secret"
        self.addCleanup(lambda: os.environ.pop("ZHIGENG_TOKEN", None))
        self.addCleanup(self.app.shutdown)
        self.addCleanup(self.temp.cleanup)

    def test_install_run_dedupe_and_state(self):
        source = self.app.install_files(files_for())
        self.assertTrue(source["enabled"])
        self.assertIsNotNone(source["next_run_at"])
        first = self.app.run_source(source["id"])
        self.assertEqual(first["status"], "success", first)
        self.assertEqual(first["notificationsSent"], 1)
        notifications = self.app.store.list_notifications()
        self.assertEqual(len(notifications), 1)
        self.assertEqual(notifications[0]["title"], "固定通知")
        self.assertEqual(self.app.store.get_source(source["id"])["state"], {"runs": 1})
        second = self.app.run_source(source["id"])
        self.assertEqual(second["status"], "success", second)
        self.assertEqual(second["notificationsSkipped"], 1)
        self.assertEqual(len(self.app.store.list_notifications()), 1)
        self.assertEqual(self.app.store.get_source(source["id"])["state"], {"runs": 2})
        self.app.update_source(source["id"], {"dedupeWindowMin": 0})
        third = self.app.run_source(source["id"])
        self.assertEqual(third["notificationsSent"], 1)
        self.assertEqual(len(self.app.store.list_notifications()), 2)

    def test_secrets_env_is_not_leaked(self):
        source = self.app.install_files(files_for())
        run = self.app.run_source(source["id"])
        self.assertEqual(run["status"], "success", run)
        self.assertNotIn("secret env leaked", run.get("stderr") or "")

    def test_script_failure_and_timeout(self):
        failing = 'import sys\nprint("boom", file=sys.stderr)\nsys.exit(3)\n'
        source = self.app.install_files(files_for("failing", script=failing))
        run = self.app.run_source(source["id"])
        self.assertEqual(run["status"], "error")
        self.assertIn("boom", run["error"])
        self.assertEqual(self.app.store.get_source("failing")["state"], {})
        slow = "import time\ntime.sleep(3)\n"
        source = self.app.install_files(files_for("slow", script=slow, timeoutSec=1))
        run = self.app.run_source("slow")
        self.assertEqual(run["status"], "timeout")
        self.assertGreaterEqual(run["durationMs"], 900)
        self.assertLess(run["durationMs"], 15000)

    def test_invalid_output_is_rejected(self):
        source = self.app.install_files(
            files_for("bad-output", script="print('not json')\n")
        )
        run = self.app.run_source(source["id"])
        self.assertEqual(run["status"], "error")
        self.assertIn("JSON", run["error"])

    def test_channels_delivery_and_source_update(self):
        mock_server = MockCaptureServer()
        thread = threading.Thread(target=mock_server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(mock_server.server_close)
        self.addCleanup(mock_server.shutdown)
        url = f"http://127.0.0.1:{mock_server.server_address[1]}/hook"
        channel = self.app.add_channel(
            {"type": "webhook", "name": "测试 Webhook", "config": {"url": url}}
        )
        source = self.app.install_files(files_for("notify-watch"))
        run = self.app.run_source(source["id"])
        self.assertEqual(run["status"], "success", run)
        self.assertEqual(len(mock_server.requests), 1)
        payload = mock_server.requests[0]
        self.assertEqual(payload["event"], "notification")
        self.assertEqual(payload["notification"]["sourceName"], "回显监控")
        notification = self.app.store.list_notifications()[0]
        self.assertEqual(notification["deliveries"][0]["ok"], True)
        # Disable all external channels, then make sure in-app still works and no HTTP is sent.
        updated = self.app.update_source(source["id"], {"channelIds": []})
        self.assertEqual(updated["channel_ids"], [])
        self.app.update_channel(channel["id"], {"enabled": False})
        run2 = self.app.run_source(source["id"])
        self.assertEqual(run2["status"], "success")
        self.assertEqual(len(mock_server.requests), 1)

    def test_channel_test_validation_and_delete(self):
        mock_server = MockCaptureServer()
        thread = threading.Thread(target=mock_server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(mock_server.server_close)
        self.addCleanup(mock_server.shutdown)
        url = f"http://127.0.0.1:{mock_server.server_address[1]}/hook"
        channel = self.app.add_channel({"type": "webhook", "config": {"url": url}})
        result = self.app.test_channel(channel["id"])
        self.assertTrue(result["ok"], result)
        self.assertEqual(mock_server.requests[0]["event"], "test")
        with self.assertRaises(AppError):
            self.app.add_channel({"type": "ntfy", "config": {"topic": ""}})
        self.app.install_files(files_for("ch-src"))
        self.app.update_source("ch-src", {"channelIds": [channel["id"]]})
        self.app.delete_channel(channel["id"])
        self.assertEqual(self.app.store.get_source("ch-src")["channel_ids"], [])

    def test_scheduler_tick_runs_due_source(self):
        source = self.app.install_files(files_for("scheduled"))
        past = to_iso(utcnow() - timedelta(minutes=1))
        self.app.store.update_source("scheduled", {"next_run_at": past})
        started = self.app.scheduler_tick()
        self.assertEqual(started, 1)
        deadline = time.time() + 8
        while time.time() < deadline:
            if self.app.store.latest_run("scheduled") and self.app.store.latest_run("scheduled")["status"] != "running":
                break
            time.sleep(0.1)
        latest = self.app.store.latest_run("scheduled")
        self.assertIsNotNone(latest)
        self.assertEqual(latest["trigger"], "schedule")
        self.assertEqual(latest["status"], "success")
        refreshed = self.app.store.get_source("scheduled")
        self.assertNotEqual(refreshed["next_run_at"], past)
        self.assertTrue(refreshed["next_run_at"] > to_iso(utcnow()))

    def test_update_schedule_and_disable(self):
        source = self.app.install_files(files_for("sched-src"))
        updated = self.app.update_source(
            "sched-src", {"schedule": "*/30 * * * *", "enabled": False, "config": {"x": 1}}
        )
        self.assertFalse(updated["enabled"])
        self.assertIsNone(updated["next_run_at"])
        self.assertEqual(updated["config"], {"x": 1})
        updated = self.app.update_source("sched-src", {"enabled": True})
        self.assertTrue(updated["enabled"])
        self.assertIsNotNone(updated["next_run_at"])
        with self.assertRaises(AppError):
            self.app.update_source("sched-src", {"schedule": "bad cron"})

    def test_install_zip_export_and_duplicate_id(self):
        files = files_for("zip-src")
        data = files_to_zip(
            {
                name: content if isinstance(content, bytes) else json.dumps(content).encode()
                for name, content in files.items()
            }
        )
        source = self.app.install_zip(data)
        self.assertEqual(source["id"], "zip-src")
        filename, exported = self.app.package_download("zip-src")
        self.assertEqual(filename, "zip-src.zip")
        self.assertIn("notify.json", files_from_zip(exported))
        with self.assertRaises(AppError):
            self.app.install_zip(data)

    def test_templates_install(self):
        source = self.app.install_template("github-status")
        self.assertEqual(source["id"], "github-status")
        self.assertEqual(source["runtime"], "python")
        with self.assertRaises(AppError):
            self.app.install_template("github-status")
        with self.assertRaises(AppError):
            self.app.install_template("missing-template")

    def test_ai_generate_and_install(self):
        ai_server = ThreadingHTTPServer(("127.0.0.1", 0), MockAIHandler)
        ai_server.daemon_threads = True
        thread = threading.Thread(target=ai_server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(ai_server.server_close)
        self.addCleanup(ai_server.shutdown)
        base_url = f"http://127.0.0.1:{ai_server.server_address[1]}/v1"
        self.app.update_ai_settings({"baseUrl": base_url, "model": "mock-model", "apiKey": "test-key"})
        result = self.app.ai_generate("每天提醒我某件事", "*/30 * * * *")
        self.assertIn("notify.json", result["files"])
        self.assertIn("check.py", result["files"])
        self.assertEqual(result["manifest"]["schedule"], "*/30 * * * *")
        source = self.app.install_files(result["files"])
        run = self.app.run_source(source["id"])
        self.assertEqual(run["status"], "success", run)
        self.assertEqual(self.app.store.list_notifications()[0]["title"], "AI 通知")
        # A second generation colliding with the existing id gets a suffix.
        expected = manifest("ai-watch", description="AI 生成", schedule="*/30 * * * *")
        self.assertEqual(expected["id"], "ai-watch")
        result2 = self.app.ai_generate("再来一个", "*/30 * * * *")
        self.assertEqual(result2["manifest"]["id"], "ai-watch-2")
        self.assertEqual(json.loads(result2["files"]["notify.json"])["id"], "ai-watch-2")

    def test_ai_settings_do_not_expose_key(self):
        self.app.update_ai_settings({"baseUrl": "https://example.com/v1", "model": "m", "apiKey": "secret"})
        public = self.app.ai_public_settings()
        self.assertTrue(public["apiKeySet"])
        self.assertNotIn("secret", json.dumps(public))
        self.app.update_ai_settings({"baseUrl": "https://example.com/v1", "model": "m", "clearApiKey": True})
        self.assertFalse(self.app.ai_public_settings()["apiKeySet"])


if __name__ == "__main__":
    unittest.main()
