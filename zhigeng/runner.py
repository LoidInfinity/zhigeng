from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import time
from pathlib import Path
from typing import Any

from .package import PRIORITIES
from .runtime_paths import python_for_scripts
from .util import truncate

MAX_CONTEXT_BYTES = 24 * 1024
MAX_STATE_BYTES = 16 * 1024
MAX_STDOUT_CHARS = 256 * 1024
MAX_STDERR_CHARS = 256 * 1024
MAX_NOTIFICATIONS = 10


class ScriptOutputError(ValueError):
    pass


def _safe_environment(context: dict[str, Any]) -> dict[str, str]:
    """Only hand the script what it needs; never inherit the server's secrets."""
    env: dict[str, str] = {}
    for key in (
        "SYSTEMROOT",
        "WINDIR",
        "COMSPEC",
        "PATH",
        "PATHEXT",
        "TEMP",
        "TMP",
        "TMPDIR",
        "HOME",
        "USERPROFILE",
        "APPDATA",
        "LOCALAPPDATA",
        "LANG",
        "LC_ALL",
        "HTTP_PROXY",
        "HTTPS_PROXY",
        "NO_PROXY",
        "ALL_PROXY",
        "http_proxy",
        "https_proxy",
        "no_proxy",
        "all_proxy",
        "SSL_CERT_FILE",
        "SSL_CERT_DIR",
        "REQUESTS_CA_BUNDLE",
        "CURL_CA_BUNDLE",
    ):
        if key in os.environ and os.environ[key]:
            env[key] = os.environ[key]
    env.update(
        {
            "PYTHONIOENCODING": "utf-8",
            "PYTHONUNBUFFERED": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONUTF8": "1",
            "NODE_NO_WARNINGS": "1",
            "SIGNAL_CONTEXT": json.dumps(context, ensure_ascii=False, separators=(",", ":")),
        }
    )
    return env


def build_context(source: dict[str, Any], now_local: str) -> dict[str, Any]:
    context = {
        "source": {"id": source["id"], "name": source["name"]},
        "config": source.get("config") or {},
        "secrets": source.get("secrets") or {},
        "state": source.get("state") or {},
        "now": now_local,
        "lastRunAt": source.get("last_run_at"),
    }
    size = len(json.dumps(context, ensure_ascii=False).encode("utf-8"))
    if size > MAX_CONTEXT_BYTES:
        raise ScriptOutputError(
            f"脚本上下文过大（{size} 字节），请精简 config / secrets 或让脚本保存更小的 state"
        )
    return context


def _kill_process_tree(process: subprocess.Popen[bytes]) -> None:
    try:
        if os.name == "nt":
            subprocess.run(
                ["taskkill", "/PID", str(process.pid), "/T", "/F"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                # taskkill is the reliable way to end descendants on Windows,
                # but it can occasionally be slow. Never let cleanup itself
                # block for many seconds.
                timeout=2,
                check=False,
            )
        else:
            os.killpg(os.getpgid(process.pid), signal.SIGKILL)
    except Exception:
        pass
    try:
        if process.poll() is None:
            process.kill()
    except Exception:
        pass


def run_script(
    package_dir: Path,
    manifest: dict[str, Any],
    context: dict[str, Any],
) -> dict[str, Any]:
    if os.environ.get("ZHIGENG_ANDROID") == "1":
        from .runner_android import run_script_android

        return run_script_android(package_dir, manifest, context)

    runtime = manifest["runtime"]
    entry = Path(package_dir) / manifest["entry"]
    env = _safe_environment(context)
    if runtime == "python":
        python = python_for_scripts()
        if not python:
            return {
                "status": "error",
                "returncode": None,
                "stdout": "",
                "stderr": "",
                "duration_ms": 0,
                "error": "找不到 Python 解释器，请安装 Python 3.11+，或使用打包版内置的 Python 运行时",
                "timed_out": False,
            }
        command = [python, str(entry)]
    elif runtime == "node":
        node = shutil.which("node") or shutil.which("node.exe")
        if not node:
            return {
                "status": "error",
                "returncode": None,
                "stdout": "",
                "stderr": "",
                "duration_ms": 0,
                "error": "找不到 Node.js 可执行文件，请安装 Node.js 或改用 Python 脚本",
                "timed_out": False,
            }
        command = [node, str(entry)]
    else:
        return {
            "status": "error",
            "returncode": None,
            "stdout": "",
            "stderr": "",
            "duration_ms": 0,
            "error": f"不支持的运行时：{runtime}",
            "timed_out": False,
        }
    started = time.perf_counter()
    popen_kwargs: dict[str, Any] = {
        "cwd": str(package_dir),
        "env": env,
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.PIPE,
        "stderr": subprocess.PIPE,
    }
    if os.name == "nt":
        popen_kwargs["creationflags"] = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    else:
        popen_kwargs["start_new_session"] = True
    try:
        process = subprocess.Popen(command, **popen_kwargs)
    except OSError as exc:
        return {
            "status": "error",
            "returncode": None,
            "stdout": "",
            "stderr": "",
            "duration_ms": int((time.perf_counter() - started) * 1000),
            "error": f"无法启动脚本：{exc}",
            "timed_out": False,
        }
    timed_out = False
    try:
        stdout_bytes, stderr_bytes = process.communicate(timeout=int(manifest.get("timeoutSec", 30)))
    except subprocess.TimeoutExpired:
        timed_out = True
        _kill_process_tree(process)
        try:
            stdout_bytes, stderr_bytes = process.communicate(timeout=8)
        except subprocess.TimeoutExpired:
            process.kill()
            stdout_bytes, stderr_bytes = b"", b""
    duration_ms = int((time.perf_counter() - started) * 1000)
    stdout = stdout_bytes.decode("utf-8", "replace")
    stderr = stderr_bytes.decode("utf-8", "replace")
    if len(stdout) > MAX_STDOUT_CHARS:
        stdout = stdout[:MAX_STDOUT_CHARS]
    if len(stderr) > MAX_STDERR_CHARS:
        stderr = stderr[:MAX_STDERR_CHARS]
    if timed_out:
        return {
            "status": "timeout",
            "returncode": process.returncode,
            "stdout": stdout,
            "stderr": stderr,
            "duration_ms": duration_ms,
            "error": f"脚本运行超时（超过 {manifest.get('timeoutSec', 30)} 秒），已终止",
            "timed_out": True,
        }
    if process.returncode != 0:
        detail = stderr.strip() or stdout.strip() or "脚本没有输出错误信息"
        return {
            "status": "error",
            "returncode": process.returncode,
            "stdout": stdout,
            "stderr": stderr,
            "duration_ms": duration_ms,
            "error": f"脚本退出码 {process.returncode}：{truncate(detail, 900)}",
            "timed_out": False,
        }
    return {
        "status": "success",
        "returncode": 0,
        "stdout": stdout,
        "stderr": stderr,
        "duration_ms": duration_ms,
        "error": None,
        "timed_out": False,
    }


def parse_script_output(stdout: str) -> dict[str, Any]:
    text = (stdout or "").strip()
    if not text:
        raise ScriptOutputError("脚本没有向 stdout 输出任何内容")
    parsed: Any = None
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        last_line = next((line.strip() for line in reversed(text.splitlines()) if line.strip()), "")
        if last_line:
            try:
                parsed = json.loads(last_line)
            except json.JSONDecodeError:
                parsed = None
    if not isinstance(parsed, dict):
        raise ScriptOutputError("脚本输出不是合法 JSON 对象（请只向 stdout 输出协议要求的 JSON）")
    raw_notifications = parsed.get("notifications", [])
    if raw_notifications is None:
        raw_notifications = []
    if not isinstance(raw_notifications, list):
        raise ScriptOutputError("输出字段 notifications 必须是数组")
    if len(raw_notifications) > MAX_NOTIFICATIONS:
        raise ScriptOutputError(f"单次运行最多返回 {MAX_NOTIFICATIONS} 条通知")
    notifications: list[dict[str, Any]] = []
    for index, item in enumerate(raw_notifications):
        label = f"notifications[{index}]"
        if not isinstance(item, dict):
            raise ScriptOutputError(f"{label} 必须是对象")
        title = str(item.get("title") or "").strip()
        if not title:
            raise ScriptOutputError(f"{label}.title 不能为空")
        body = str(item.get("body") or "").strip()
        url = str(item.get("url") or "").strip()
        if url:
            if not (url.startswith("http://") or url.startswith("https://")):
                raise ScriptOutputError(f"{label}.url 只允许 http(s) 地址")
            if any(ch.isspace() for ch in url) or len(url) > 2000:
                raise ScriptOutputError(f"{label}.url 格式无效")
        priority = str(item.get("priority") or "normal").strip().lower()
        if priority not in PRIORITIES:
            raise ScriptOutputError(f"{label}.priority 只能是 low / normal / high / urgent")
        raw_tags = item.get("tags") or []
        if not isinstance(raw_tags, list):
            raise ScriptOutputError(f"{label}.tags 必须是数组")
        tags = [str(tag).strip()[:32] for tag in raw_tags if str(tag).strip()][:10]
        dedupe_key = item.get("dedupeKey")
        if dedupe_key is not None:
            dedupe_key = str(dedupe_key).strip()[:300] or None
        notifications.append(
            {
                "title": title[:200],
                "body": body[:4000],
                "url": url,
                "priority": priority,
                "tags": tags,
                "dedupeKey": dedupe_key,
            }
        )
    raw_state = parsed.get("state")
    state: dict[str, Any] | None = None
    if "state" in parsed:
        if not isinstance(raw_state, dict):
            raise ScriptOutputError("输出字段 state 必须是对象")
        raw_state_bytes = json.dumps(raw_state, ensure_ascii=False).encode("utf-8")
        if len(raw_state_bytes) > MAX_STATE_BYTES:
            raise ScriptOutputError(f"state 过大（上限 {MAX_STATE_BYTES} 字节），请只保存必要字段")
        state = raw_state
    summary = str(parsed.get("summary") or "").strip()[:400]
    return {"notifications": notifications, "state": state, "summary": summary}


def notification_fingerprint(source_id: str, notification: dict[str, Any]) -> str:
    import hashlib

    raw = "\n".join(
        [
            source_id,
            notification.get("title", ""),
            notification.get("body", ""),
            notification.get("url", ""),
        ]
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()
