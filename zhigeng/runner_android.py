"""Best-effort in-process monitor execution for the Android build.

Android apps cannot launch a standalone Python interpreter the way the desktop
runner does. The app therefore executes Python monitors inside the app process,
serially, while capturing stdout/stderr and restoring process state afterwards.
Timeouts are signalled asynchronously to the script thread; this is best-effort
and cannot interrupt a script that is stuck inside a blocking native call.
Node.js monitors are not supported by the Android build.
"""

from __future__ import annotations

import ctypes
import io
import json
import os
import queue
import sys
import threading
import time
import traceback
from pathlib import Path
from typing import Any

MAX_STDOUT_CHARS = 256 * 1024
MAX_STDERR_CHARS = 256 * 1024

_runner_lock = threading.Lock()


class _ScriptTimeout(BaseException):
    pass


def _async_raise(thread: threading.Thread, exc_type: type[BaseException]) -> None:
    ident = getattr(thread, "ident", None)
    if ident is None or not thread.is_alive():
        return
    try:
        # This is the long-standing best-effort way to interrupt Python bytecode
        # in another thread. It is not a hard real-time or process boundary.
        result = ctypes.pythonapi.PyThreadState_SetAsyncExc(
            ctypes.c_ulong(ident), ctypes.py_object(exc_type)
        )
        if result > 1:
            ctypes.pythonapi.PyThreadState_SetAsyncExc(ctypes.c_ulong(ident), None)
    except Exception:
        pass


def _error(
    message: str,
    *,
    started: float,
    returncode: int | None = 1,
    timed_out: bool = False,
    stdout: str = "",
    stderr: str = "",
) -> dict[str, Any]:
    return {
        "status": "timeout" if timed_out else "error",
        "returncode": returncode,
        "stdout": stdout,
        "stderr": stderr,
        "duration_ms": int((time.perf_counter() - started) * 1000),
        "error": message,
        "timed_out": timed_out,
    }


def run_script_android(
    package_dir: Path,
    manifest: dict[str, Any],
    context: dict[str, Any],
) -> dict[str, Any]:
    started = time.perf_counter()
    runtime = manifest.get("runtime")
    if runtime == "node":
        return _error(
            "Android 版暂不支持 Node.js 监控脚本，请使用 Python 脚本",
            started=started,
            returncode=None,
        )
    if runtime != "python":
        return _error(f"不支持的运行时：{runtime}", started=started, returncode=None)

    entry = Path(package_dir) / str(manifest.get("entry") or "")
    try:
        source = entry.read_text(encoding="utf-8")
    except OSError as exc:
        return _error(f"无法读取脚本入口：{exc}", started=started, returncode=None)

    timeout_sec = max(1, int(manifest.get("timeoutSec", 30)))
    context_json = json.dumps(
        context, ensure_ascii=False, separators=(",", ":")
    )
    result_queue: queue.Queue[tuple[int, str | None]] = queue.Queue(maxsize=1)

    with _runner_lock:
        started = time.perf_counter()
        old_cwd = os.getcwd()
        old_stdout = sys.stdout
        old_stderr = sys.stderr
        old_argv = list(sys.argv)
        old_path = list(sys.path)
        old_context = os.environ.get("SIGNAL_CONTEXT")
        out = io.StringIO()
        err = io.StringIO()
        worker: threading.Thread | None = None
        timed_out = False
        exit_code = 0

        def target() -> None:
            try:
                code = compile(source, str(entry), "exec")
                namespace = {
                    "__name__": "__main__",
                    "__file__": str(entry),
                    "__package__": None,
                    "__builtins__": __builtins__,
                }
                exec(code, namespace, namespace)
                result_queue.put((0, None))
            except SystemExit as exc:
                if exc.code in (None, 0):
                    result_queue.put((0, None))
                elif isinstance(exc.code, int):
                    result_queue.put((int(exc.code), f"脚本以退出码 {exc.code} 结束"))
                else:
                    traceback.print_exc()
                    result_queue.put((1, str(exc.code)))
            except BaseException as exc:  # noqa: BLE001 - mirror script exit behavior
                traceback.print_exc()
                result_queue.put((1, f"{type(exc).__name__}: {exc}"))

        try:
            os.environ["SIGNAL_CONTEXT"] = context_json
            os.chdir(package_dir)
            sys.argv = [str(entry)]
            sys.path.insert(0, str(package_dir))
            sys.stdout = out
            sys.stderr = err
            worker = threading.Thread(
                target=target, name="zhigeng-android-monitor", daemon=True
            )
            worker.start()
            worker.join(timeout_sec)
            if worker.is_alive():
                timed_out = True
                _async_raise(worker, _ScriptTimeout)
                worker.join(timeout=2)
            else:
                try:
                    exit_code, error_message = result_queue.get_nowait()
                except queue.Empty:
                    exit_code, error_message = 1, "脚本线程异常结束"
                if exit_code not in (0, None):
                    result = _error(
                        error_message or f"脚本以退出码 {exit_code} 结束",
                        started=started,
                        returncode=exit_code,
                        stdout=out.getvalue()[:MAX_STDOUT_CHARS],
                        stderr=err.getvalue()[:MAX_STDERR_CHARS],
                    )
                    return result

            if timed_out:
                return _error(
                    f"脚本运行超时（超过 {timeout_sec} 秒）",
                    started=started,
                    returncode=None,
                    timed_out=True,
                    stdout=out.getvalue()[:MAX_STDOUT_CHARS],
                    stderr=err.getvalue()[:MAX_STDERR_CHARS],
                )
            return {
                "status": "success",
                "returncode": 0,
                "stdout": out.getvalue()[:MAX_STDOUT_CHARS],
                "stderr": err.getvalue()[:MAX_STDERR_CHARS],
                "duration_ms": int((time.perf_counter() - started) * 1000),
                "error": None,
                "timed_out": False,
            }
        except Exception as exc:  # noqa: BLE001
            traceback.print_exc()
            return_error = _error(
                f"运行脚本时发生内部错误：{exc}",
                started=started,
                returncode=1,
                stdout=out.getvalue()[:MAX_STDOUT_CHARS],
                stderr=err.getvalue()[:MAX_STDERR_CHARS],
            )
            return return_error
        finally:
            sys.stdout = old_stdout
            sys.stderr = old_stderr
            sys.argv = old_argv
            sys.path[:] = old_path
            try:
                os.chdir(old_cwd)
            except OSError:
                pass
            if old_context is None:
                os.environ.pop("SIGNAL_CONTEXT", None)
            else:
                os.environ["SIGNAL_CONTEXT"] = old_context
