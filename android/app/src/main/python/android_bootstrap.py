"""Chaquopy entry points called from ZhigengService.

The Python backend itself is shipped as APK assets instead of as Chaquopy
modules, so the bridge only adds the extracted backend directory to sys.path and
then calls the normal Android runtime entry point.
"""

import os
import sys


def start(backend_dir, data_dir, web_dir, templates_dir, port):
    backend_dir = os.path.abspath(backend_dir)
    if backend_dir not in sys.path:
        sys.path.insert(0, backend_dir)
    os.environ["ZHIGENG_ANDROID"] = "1"
    from zhigeng.android_runtime import start_server

    return start_server(
        data_dir=data_dir,
        web_dir=web_dir,
        templates_dir=templates_dir,
        port=int(port),
    )


def stop():
    from zhigeng.android_runtime import stop_server

    stop_server()
