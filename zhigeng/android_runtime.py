"""Android runtime entry points for the Chaquopy-hosted Python service.

The Android app extracts the Python source, web UI and templates to its private
files directory, then calls into this module to start the same HTTP service and
scheduler used on desktop. Monitoring scripts run inside the app process (see
runner_android.py), so Android builds currently support Python scripts only.
"""

from __future__ import annotations

import os
import threading
from pathlib import Path
from typing import Any

_lock = threading.Lock()
_state: dict[str, Any] = {}


def start_server(
    *,
    data_dir: str,
    web_dir: str,
    templates_dir: str,
    port: int = 8765,
) -> int:
    """Start the local HTTP server and scheduler once; return the bound port."""
    with _lock:
        if _state.get("server") is not None:
            address = _state["server"].server_address
            return int(address[1])

        os.environ["ZHIGENG_ANDROID"] = "1"
        from .server import ensure_access_token, make_server
        from .service import App

        data_path = Path(data_dir).expanduser().resolve()
        data_path.mkdir(parents=True, exist_ok=True)
        token, _ = ensure_access_token(data_path)
        app = App(
            data_path,
            web_dir=web_dir,
            templates_dir=templates_dir,
            start_scheduler=True,
        )
        try:
            server = make_server(
                app,
                token=token,
                host="127.0.0.1",
                port=int(port),
                no_auth=False,
                verbose=False,
            )
        except Exception:
            app.shutdown(wait=False)
            raise

        thread = threading.Thread(
            target=server.serve_forever,
            kwargs={"poll_interval": 0.5},
            name="zhigeng-android-server",
            daemon=True,
        )
        thread.start()
        _state.update(app=app, server=server, thread=thread)
        return int(server.server_address[1])


def stop_server() -> None:
    """Stop the local server and scheduler. Safe to call when not running."""
    with _lock:
        server = _state.pop("server", None)
        app = _state.pop("app", None)
        thread = _state.pop("thread", None)

    if server is None:
        return
    try:
        server.shutdown()
    finally:
        server.server_close()
    if app is not None:
        # Don't block Android service teardown on an in-flight monitor script.
        app.shutdown(wait=False)
    if thread is not None and thread.is_alive() and thread is not threading.current_thread():
        thread.join(timeout=5)
