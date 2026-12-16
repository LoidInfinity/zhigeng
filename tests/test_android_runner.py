import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from zhigeng import ai as ai_module
from zhigeng.runner import run_script
from zhigeng.service import App, AppError


def android_manifest(**overrides):
    value = {
        "id": "android-test",
        "name": "Android test",
        "version": "1.0.0",
        "description": "Android runner test",
        "runtime": "python",
        "entry": "check.py",
        "schedule": "0 0 * * *",
        "timeoutSec": 5,
        "config": {},
        "secrets": [],
        "dedupeWindowMin": 0,
    }
    value.update(overrides)
    return value


class AndroidRunnerTests(unittest.TestCase):
    def run_android(self, package_dir, manifest):
        with mock.patch.dict(os.environ, {"ZHIGENG_ANDROID": "1"}):
            return run_script(
                Path(package_dir),
                manifest,
                {
                    "source": {"id": "android-test", "name": "Android test"},
                    "config": {"symbol": "600519"},
                    "secrets": {},
                    "state": {},
                    "now": "2026-12-16T12:00:00+08:00",
                },
            )

    def test_android_runs_python_with_context_and_working_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "helper.txt").write_text("helper-ok", encoding="utf-8")
            (root / "check.py").write_text(
                "import json\n"
                "import os\n"
                "ctx = json.loads(os.environ['SIGNAL_CONTEXT'])\n"
                "with open('helper.txt', encoding='utf-8') as handle:\n"
                "    helper = handle.read()\n"
                "print(json.dumps({'symbol': ctx['config']['symbol'], 'helper': helper}))\n"
                "print('diagnostic', file=__import__('sys').stderr)\n",
                encoding="utf-8",
            )
            result = self.run_android(directory, android_manifest())
            self.assertEqual(result["status"], "success", result)
            payload = json.loads(result["stdout"])
            self.assertEqual(payload, {"symbol": "600519", "helper": "helper-ok"})
            self.assertIn("diagnostic", result["stderr"])

    def test_android_timeout_marks_timed_out(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "check.py").write_text(
                "import time\nwhile True:\n    time.sleep(0.05)\n",
                encoding="utf-8",
            )
            result = self.run_android(directory, android_manifest(timeoutSec=1))
            self.assertEqual(result["status"], "timeout", result)
            self.assertTrue(result["timed_out"])
            self.assertLess(result["duration_ms"], 5000)

    def test_android_rejects_node_scripts(self):
        with tempfile.TemporaryDirectory() as directory:
            result = self.run_android(
                directory,
                android_manifest(runtime="node", entry="check.js"),
            )
            self.assertEqual(result["status"], "error")
            self.assertIn("Node", result["error"])

    def test_android_rejects_installing_node_packages(self):
        with tempfile.TemporaryDirectory() as directory:
            app = App(Path(directory), start_scheduler=False)
            try:
                with mock.patch.dict(os.environ, {"ZHIGENG_ANDROID": "1"}):
                    with self.assertRaises(AppError) as raised:
                        app.install_files(
                            {
                                "notify.json": android_manifest(
                                    runtime="node", entry="check.js"
                                ),
                                "check.js": "console.log('test')",
                            }
                        )
                self.assertIn("Node", str(raised.exception))
            finally:
                app.shutdown()

    def test_android_rejects_ai_generated_node_package(self):
        content = json.dumps(
            {
                "summary": "Node 测试",
                "files": {
                    "notify.json": json.dumps(
                        android_manifest(runtime="node", entry="check.js")
                    ),
                    "check.js": "console.log('test')",
                },
            }
        )
        response = {"choices": [{"message": {"content": content}}]}
        with mock.patch.object(
            ai_module, "_chat_completion", return_value=response
        ) as chat:
            with mock.patch.dict(os.environ, {"ZHIGENG_ANDROID": "1"}):
                with self.assertRaises(ai_module.AIError) as raised:
                    ai_module.generate_package(
                        {},
                        "写一个 Node 监控",
                        "0 0 * * *",
                        timezone="Asia/Shanghai",
                        existing_ids=[],
                    )
        self.assertIn("Node", str(raised.exception))
        self.assertIn("Android 运行环境", chat.call_args.args[1][0]["content"])


if __name__ == "__main__":
    unittest.main()
