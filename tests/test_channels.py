import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

from zhigeng import channels
from zhigeng.channels import CHANNEL_TYPES, ChannelError, send_channel, validate_channel_config


class CaptureServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self):
        self.requests = []
        super().__init__(("127.0.0.1", 0), CaptureHandler)


class CaptureHandler(BaseHTTPRequestHandler):
    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length)
        self.server.requests.append(
            {"path": self.path, "headers": dict(self.headers), "body": raw.decode("utf-8", "replace")}
        )
        if self.path.startswith("/ntfy") or self.path.startswith("/bark"):
            payload = {"code": 200, "message": "ok"} if self.path.startswith("/bark") else {"id": "x"}
        elif self.path.startswith("/wecom"):
            payload = {"errcode": 0, "errmsg": "ok"}
        elif self.path.startswith("/feishu"):
            payload = {"code": 0, "msg": "success"}
        elif self.path.startswith("/dingtalk"):
            payload = {"errcode": 0, "errmsg": "ok"}
        else:
            payload = {"ok": True}
        body = json.dumps(payload).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


class ChannelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = CaptureServer()
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.server.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        self.server.requests.clear()

    def notification(self, title="测试通知"):
        return {
            "id": "n1",
            "sourceId": "src",
            "sourceName": "测试源",
            "title": title,
            "body": "正文内容",
            "url": "https://example.com/x",
            "priority": "high",
            "tags": ["test"],
            "createdAt": "2026-01-01T00:00:00Z",
        }

    def test_channel_metadata_has_required_types(self):
        types = {item["type"] for item in CHANNEL_TYPES}
        for expected in ("ntfy", "bark", "telegram", "wecom", "feishu", "dingtalk", "webhook"):
            self.assertIn(expected, types)

    def test_validation(self):
        with self.assertRaises(ChannelError):
            validate_channel_config("ntfy", {"topic": ""})
        with self.assertRaises(ChannelError):
            validate_channel_config("webhook", {"url": "ftp://example.com"})
        with self.assertRaises(ChannelError):
            validate_channel_config("webhook", {"url": "https://example.com", "headers": {"X": 1}})
        config = validate_channel_config("ntfy", {"topic": "abc"})
        self.assertEqual(config["serverUrl"], "https://ntfy.sh")
        with self.assertRaises(ChannelError):
            validate_channel_config("unknown", {})

    def test_ntfy_and_bark_delivery(self):
        ntfy = {
            "id": "c1",
            "name": "ntfy",
            "type": "ntfy",
            "config": {"serverUrl": self.base + "/ntfy", "topic": "topic-1", "token": "tk_test"},
        }
        result = send_channel(ntfy, self.notification())
        self.assertTrue(result["ok"], result)
        request = self.server.requests[-1]
        self.assertTrue(request["path"].startswith("/ntfy/"))
        self.assertEqual(request["headers"].get("Authorization"), "Bearer tk_test")
        payload = json.loads(request["body"])
        self.assertEqual(payload["topic"], "topic-1")
        self.assertEqual(payload["click"], "https://example.com/x")
        self.assertEqual(payload["priority"], 4)

        bark = {
            "id": "c2",
            "name": "bark",
            "type": "bark",
            "config": {"serverUrl": self.base + "/bark", "key": "device-key"},
        }
        result = send_channel(bark, self.notification())
        self.assertTrue(result["ok"], result)
        self.assertTrue(self.server.requests[-1]["path"].startswith("/bark/device-key"))

    def test_chinese_im_webhooks(self):
        cases = [
            ("wecom", {"webhook": self.base + "/wecom"}, {"errcode": 0}),
            ("feishu", {"webhook": self.base + "/feishu"}, {"code": 0}),
            ("dingtalk", {"webhook": self.base + "/dingtalk", "secret": "SECtest"}, {"errcode": 0}),
        ]
        for channel_type, config, expected in cases:
            with self.subTest(channel_type=channel_type):
                result = send_channel(
                    {"id": channel_type, "name": channel_type, "type": channel_type, "config": config},
                    self.notification(),
                )
                self.assertTrue(result["ok"], result)
                last = self.server.requests[-1]
                payload = json.loads(last["body"])
                if channel_type == "feishu":
                    self.assertEqual(payload["msg_type"], "text")
                    self.assertIn("测试通知", payload["content"]["text"])
                else:
                    self.assertEqual(payload["msgtype"], "markdown")
                    self.assertIn("正文内容", payload["markdown"]["text"] if channel_type == "dingtalk" else payload["markdown"]["content"])
                if channel_type == "dingtalk":
                    self.assertIn("timestamp=", last["path"])
                    self.assertIn("sign=", last["path"])

    def test_generic_webhook_payload_and_test_flag(self):
        channel = {
            "id": "c3",
            "name": "webhook",
            "type": "webhook",
            "config": {"url": self.base + "/hook", "headers": {"X-Secret": "abc"}},
        }
        result = send_channel(channel, self.notification(), test=True)
        self.assertTrue(result["ok"], result)
        last = self.server.requests[-1]
        self.assertEqual(last["headers"].get("X-Secret"), "abc")
        payload = json.loads(last["body"])
        self.assertEqual(payload["event"], "test")
        self.assertEqual(payload["notification"]["sourceName"], "测试源")
        self.assertEqual(payload["notification"]["title"], "测试通知")

    def test_api_error_is_reported(self):
        with mock.patch.object(
            channels,
            "_http_json",
            return_value=channels._HttpResult(200, '{"errcode": 40001, "errmsg": "bad secret"}'),
        ):
            result = send_channel(
                {
                    "id": "c4",
                    "name": "wecom",
                    "type": "wecom",
                    "config": {"webhook": "https://example.com"},
                },
                self.notification(),
            )
        self.assertFalse(result["ok"])
        self.assertIn("bad secret", result["error"])

    def test_network_error_is_reported(self):
        with mock.patch.object(channels, "_http_json", side_effect=ChannelError("网络请求失败：offline")):
            result = send_channel(
                {
                    "id": "c5",
                    "name": "webhook",
                    "type": "webhook",
                    "config": {"url": "https://example.com"},
                },
                self.notification(),
            )
        self.assertFalse(result["ok"])
        self.assertIn("offline", result["error"])


if __name__ == "__main__":
    unittest.main()
