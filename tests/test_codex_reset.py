import json
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from zhigeng.service import App


def reset_event(event_id, announced_at, summary, url=None, event_type="reset", group="reset"):
    return {
        "id": event_id,
        "date": announced_at[:10],
        "type": event_type,
        "group": group,
        "summary": summary,
        "localized_summary": summary,
        "url": url or f"https://x.com/thsottiaux/status/{event_id}",
        "announced_at": announced_at,
        "announcement_state": "announced",
        "scope": "global",
    }


class FeedServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self):
        self.feed = {"events": []}
        super().__init__(("127.0.0.1", 0), FeedHandler)


class FeedHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != "/feed":
            self.send_error(404)
            return
        data = json.dumps(self.server.feed, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


class CodexResetTemplateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="zhigeng-codex-reset-")
        self.app = App(Path(self.temp.name), start_scheduler=False)
        self.addCleanup(self.app.shutdown)
        self.addCleanup(self.temp.cleanup)
        self.feed_server = FeedServer()
        self.thread = threading.Thread(target=self.feed_server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.feed_server.server_close)
        self.addCleanup(self.feed_server.shutdown)
        self.feed_url = f"http://127.0.0.1:{self.feed_server.server_address[1]}/feed"
        self.feed_server.feed = {
            "fetched_at": "2026-12-15T12:00:00Z",
            "stale": False,
            "events": [
                reset_event("1001", "2026-12-02T04:46:02.000Z", "Global reset tomorrow around 4pm PST."),
                reset_event("1000", "2026-12-01T04:00:00.000Z", "Reset landed."),
            ],
        }
        source = self.app.install_template("codex-reset")
        self.source_id = source["id"]
        self.app.update_source(
            self.source_id,
            {
                "config": {
                    "feed_url": self.feed_url,
                    "fallback_feed_url": "",
                    "include_banked": False,
                }
            },
        )

    def run_once(self):
        run = self.app.run_source(self.source_id)
        self.assertEqual(run["status"], "success", run)
        return run, self.app.store.list_notifications(20)

    def test_template_is_listed(self):
        template = next(
            item for item in self.app.state_payload()["templates"] if item["id"] == "codex-reset"
        )
        self.assertEqual(template["name"], "Codex 额度重置")
        self.assertTrue(template["installed"])

    def test_initial_notification_then_only_new_events(self):
        run, notifications = self.run_once()
        self.assertEqual(run["notificationsSent"], 1)
        self.assertEqual(notifications[0]["title"], "Codex 重置追踪已启用")
        self.assertIn("codex-reset.com", notifications[0]["body"])

        run, notifications = self.run_once()
        self.assertEqual(run["notificationsSent"], 0)
        self.assertEqual(run["notificationsSkipped"], 0)

        self.feed_server.feed["events"].insert(
            0,
            reset_event("1002", "2026-12-15T10:00:00.000Z", "Reset landed for everyone."),
        )
        run, notifications = self.run_once()
        self.assertEqual(run["notificationsSent"], 1)
        new = next(item for item in notifications if item["title"] == "Codex 额度重置有新消息")
        self.assertIn("Reset landed for everyone.", new["body"])
        self.assertTrue(new["url"].endswith("/1002"))

    def test_ignored_banked_events_and_mode_change(self):
        self.feed_server.feed["events"].insert(
            0,
            reset_event(
                "2001",
                "2026-12-14T10:00:00.000Z",
                "A banked reset is available.",
                event_type="credits",
                group="credits",
            ),
        )
        run, _ = self.run_once()
        self.assertEqual(run["notificationsSent"], 1)  # initial baseline

        run, _ = self.run_once()
        self.assertEqual(run["notificationsSent"], 0)
        source = self.app.store.get_source(self.source_id)
        config = dict(source["config"])
        config["include_banked"] = True
        self.app.update_source(self.source_id, {"config": config})

        run, _ = self.run_once()
        self.assertEqual(run["notificationsSent"], 0)  # toggling a mode rebaselines
        self.feed_server.feed["events"].insert(
            0,
            reset_event(
                "2002",
                "2026-12-15T11:00:00.000Z",
                "Another banked reset landed.",
                event_type="credits",
                group="credits",
            ),
        )
        run, notifications = self.run_once()
        self.assertEqual(run["notificationsSent"], 1)
        self.assertEqual(notifications[0]["title"], "Codex 重置卡有新消息")

    def test_fetch_failure_is_reported(self):
        self.feed_server.feed = {"unexpected": True}
        run = self.app.run_source(self.source_id)
        self.assertEqual(run["status"], "error")
        self.assertIn("events", run["error"])
        self.assertEqual(self.app.store.list_notifications(20), [])


if __name__ == "__main__":
    unittest.main()
