import http.client
import json
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from zhigeng.package import files_to_zip
from zhigeng.server import make_server
from zhigeng.service import App


TOKEN = "test-token-123"


def source_manifest(source_id="api-source", **overrides):
    value = {
        "id": source_id,
        "name": "API 监控",
        "version": "1.0.0",
        "description": "API test",
        "runtime": "python",
        "entry": "check.py",
        "schedule": "*/30 * * * *",
        "timeoutSec": 5,
        "config": {},
        "secrets": [],
        "dedupeWindowMin": 0,
    }
    value.update(overrides)
    return value


def source_files(source_id="api-source"):
    script = (
        "import json\n"
        "print(json.dumps({'notifications': [{'title': '接口通知', 'body': '来自 API 测试', "
        "'url': 'https://example.com'}], 'state': {'ok': True}, 'summary': 'api ok'}, "
        "ensure_ascii=False))\n"
    )
    return {"notify.json": source_manifest(source_id), "check.py": script}


class _CaptureServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self):
        self.requests = []
        super().__init__(("127.0.0.1", 0), _CaptureHandler)


class _CaptureHandler(BaseHTTPRequestHandler):
    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        self.server.requests.append(self.rfile.read(length))
        body = b'{"ok": true}'
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="zhigeng-api-")
        self.app = App(Path(self.temp.name), start_scheduler=False)
        self.server = make_server(self.app, token=TOKEN, host="127.0.0.1", port=0)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.port = self.server.server_address[1]
        self.connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=15)
        self.addCleanup(self.temp.cleanup)
        self.addCleanup(self.app.shutdown)
        self.addCleanup(self._stop_server)

    def _stop_server(self):
        try:
            self.connection.close()
        except Exception:
            pass
        self.server.shutdown()
        self.server.server_close()

    def request(self, method, path, body=None, headers=None, auth=True):
        request_headers = {"Accept": "application/json"}
        if auth:
            request_headers["Authorization"] = f"Bearer {TOKEN}"
        if headers:
            request_headers.update(headers)
        if isinstance(body, (dict, list)):
            payload = json.dumps(body, ensure_ascii=False).encode("utf-8")
            request_headers.setdefault("Content-Type", "application/json")
        elif isinstance(body, str):
            payload = body.encode("utf-8")
        else:
            payload = body
        self.connection.request(method, path, body=payload, headers=request_headers)
        response = self.connection.getresponse()
        data = response.read()
        return response.status, response.getheaders(), data

    def json_request(self, method, path, body=None, headers=None, auth=True):
        status, response_headers, data = self.request(method, path, body, headers, auth)
        try:
            parsed = json.loads(data.decode("utf-8")) if data else None
        except json.JSONDecodeError:
            parsed = None
        return status, response_headers, parsed

    def test_auth_bearer_and_cookie(self):
        status, _, payload = self.json_request("GET", "/api/state", auth=False)
        self.assertEqual(status, 401)
        self.assertIn("error", payload)
        status, _, _ = self.json_request(
            "POST", "/api/login", {"token": "wrong-token"}, auth=False
        )
        self.assertEqual(status, 401)
        status, headers, payload = self.json_request(
            "POST", "/api/login", {"token": TOKEN}, auth=False
        )
        self.assertEqual(status, 200)
        cookie = dict(headers).get("Set-Cookie")
        self.assertIn("HttpOnly", cookie)
        self.assertIn("SameSite=Strict", cookie)
        status, _, payload = self.json_request(
            "GET", "/api/state", headers={"Cookie": cookie.split(";", 1)[0]}, auth=False
        )
        self.assertEqual(status, 200)
        self.assertEqual(payload["appName"], "知更")
        self.assertTrue(payload["ai"]["configured"] is False)

    def test_keep_alive_with_unused_request_body(self):
        status, _, _ = self.request("POST", "/api/notifications/read-all", {"ignored": True})
        self.assertEqual(status, 200)
        status, _, payload = self.json_request("GET", "/api/state")
        self.assertEqual(status, 200)
        self.assertEqual(payload["sources"], [])

    def test_source_install_run_read_and_package(self):
        status, _, payload = self.json_request(
            "POST", "/api/sources", {"files": source_files()}
        )
        self.assertEqual(status, 201, payload)
        self.assertEqual(payload["source"]["id"], "api-source")
        status, _, payload = self.json_request("POST", "/api/sources/api-source/run")
        self.assertEqual(status, 200, payload)
        self.assertEqual(payload["run"]["status"], "success")
        self.assertEqual(payload["run"]["notificationsSent"], 1)
        status, _, state = self.json_request("GET", "/api/state")
        self.assertEqual(status, 200)
        self.assertEqual(state["unreadCount"], 1)
        notification = state["notifications"][0]
        self.assertEqual(notification["title"], "接口通知")
        self.assertEqual(notification["sourceName"], "API 监控")
        notification_id = notification["id"]
        status, _, payload = self.json_request(
            "POST", f"/api/notifications/{notification_id}/read", {"read": True}
        )
        self.assertEqual(status, 200)
        status, _, state = self.json_request("GET", "/api/state")
        self.assertEqual(state["unreadCount"], 0)
        status, headers, data = self.request("GET", "/api/sources/api-source/package")
        self.assertEqual(status, 200)
        self.assertIn("attachment", dict(headers).get("Content-Disposition", ""))
        self.assertTrue(data.startswith(b"PK"))
        status, _, payload = self.json_request(
            "PATCH",
            "/api/sources/api-source",
            {"enabled": False, "schedule": "0 9 * * *", "dedupeWindowMin": 30, "config": {"x": 1}},
        )
        self.assertEqual(status, 200, payload)
        self.assertFalse(payload["source"]["enabled"])
        self.assertIsNone(payload["source"]["nextRunAt"])
        self.assertEqual(payload["source"]["config"], {"x": 1})
        status, _, payload = self.json_request("DELETE", "/api/sources/api-source")
        self.assertEqual(status, 200)
        status, _, state = self.json_request("GET", "/api/state")
        self.assertEqual(state["sources"], [])
        self.assertEqual(state["notifications"], [])

    def test_zip_import_and_template_endpoints(self):
        files = source_files("zip-api")
        files["notify.json"] = json.dumps(source_manifest("zip-api")).encode("utf-8")
        files["check.py"] = files["check.py"].encode("utf-8") if isinstance(files["check.py"], str) else files["check.py"]
        archive = files_to_zip(files)
        status, _, payload = self.json_request(
            "POST",
            "/api/sources/import",
            archive,
            headers={"Content-Type": "application/zip"},
        )
        self.assertEqual(status, 201, payload)
        self.assertEqual(payload["source"]["id"], "zip-api")
        status, _, payload = self.json_request("POST", "/api/templates/github-status/install")
        self.assertEqual(status, 201, payload)
        self.assertEqual(payload["source"]["id"], "github-status")
        status, headers, data = self.request("GET", "/api/templates/github-status/download")
        self.assertEqual(status, 200)
        self.assertTrue(data.startswith(b"PK"))
        status, _, state = self.json_request("GET", "/api/state")
        installed = {item["id"] for item in state["sources"]}
        self.assertEqual(installed, {"zip-api", "github-status"})
        template = next(item for item in state["templates"] if item["id"] == "github-status")
        self.assertTrue(template["installed"])

    def test_channel_endpoints_with_local_webhook(self):
        capture = _CaptureServer()
        capture_thread = threading.Thread(target=capture.serve_forever, daemon=True)
        capture_thread.start()
        self.addCleanup(capture.server_close)
        self.addCleanup(capture.shutdown)
        url = f"http://127.0.0.1:{capture.server_address[1]}/hook"
        status, _, payload = self.json_request(
            "POST", "/api/channels", {"type": "webhook", "name": "本地钩子", "config": {"url": url}}
        )
        self.assertEqual(status, 201, payload)
        channel_id = payload["channel"]["id"]
        status, _, payload = self.json_request("POST", f"/api/channels/{channel_id}/test")
        self.assertEqual(status, 200, payload)
        self.assertTrue(payload["result"]["ok"], payload)
        status, _, payload = self.json_request(
            "PATCH", f"/api/channels/{channel_id}", {"enabled": False}
        )
        self.assertEqual(status, 200)
        self.assertFalse(payload["channel"]["enabled"])
        status, _, payload = self.json_request("DELETE", f"/api/channels/{channel_id}")
        self.assertEqual(status, 200)
        status, _, state = self.json_request("GET", "/api/state")
        self.assertEqual(state["channels"], [])

    def test_origin_check_and_validation_errors(self):
        status, _, payload = self.json_request(
            "POST",
            "/api/channels",
            {"type": "ntfy", "config": {"topic": ""}},
        )
        self.assertEqual(status, 400)
        self.assertIn("不能为空", payload["error"])
        status, _, _ = self.json_request(
            "POST",
            "/api/notifications/read-all",
            None,
            {"Origin": "https://evil.example"},
        )
        self.assertEqual(status, 403)

    def test_static_shell_and_security_headers(self):
        status, headers, data = self.request("GET", "/", auth=False)
        self.assertEqual(status, 200)
        self.assertIn(b"<!doctype html>", data.lower())
        header_map = dict(headers)
        self.assertIn("Content-Security-Policy", header_map)
        self.assertEqual(header_map.get("X-Content-Type-Options"), "nosniff")
        status, _, data = self.request("GET", "/app.js", auth=False)
        self.assertEqual(status, 200)
        self.assertGreater(len(data), 1000)
        status, _, data = self.request("GET", "/manifest.webmanifest", auth=False)
        self.assertEqual(status, 200)
        manifest = json.loads(data.decode("utf-8"))
        # A stable, app-specific PWA id keeps this app from being merged with
        # another web app that once used the same origin.
        self.assertEqual(manifest.get("id"), "/zhigeng/")
        self.assertEqual(manifest.get("short_name"), "知更")
        status, _, data = self.request("GET", "/sw.js", auth=False)
        self.assertEqual(status, 200)
        self.assertIn(b"zhigeng-shell-v2", data)


if __name__ == "__main__":
    unittest.main()
