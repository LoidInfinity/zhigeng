"""Locations that differ between running from source and from a frozen app.

The packaged Windows build is a PyInstaller one-file executable. Its bundled
web assets and templates live under ``sys._MEIPASS``. Monitor scripts still run
in separate Python processes, so the packaged app also ships an embeddable
Python distribution under ``python/`` and points the runner at that interpreter.
"""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"))


def resource_root() -> Path:
    """Directory containing bundled web/, templates/ and (packaged) python/."""
    if is_frozen():
        return Path(getattr(sys, "_MEIPASS")).resolve()
    return Path(__file__).resolve().parent.parent


def default_data_dir() -> Path:
    """Persistent data directory used when --data-dir is not supplied."""
    override = os.environ.get("ZHIGENG_DATA_DIR", "").strip()
    if override:
        return Path(override).expanduser().resolve()
    if not is_frozen():
        return resource_root() / "data"
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local"))
        return (base / "Zhigeng" / "data").resolve()
    if sys.platform == "darwin":
        return (Path.home() / "Library" / "Application Support" / "Zhigeng" / "data").resolve()
    xdg_data_home = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return (Path(xdg_data_home) / "zhigeng" / "data").resolve()


def bundled_python() -> Path | None:
    root = resource_root() / "python"
    if os.name == "nt":
        candidate = root / "python.exe"
        return candidate if candidate.is_file() else None
    for candidate in (root / "bin" / "python3", root / "bin" / "python"):
        if candidate.is_file():
            return candidate
    return None


def python_for_scripts() -> str | None:
    """Interpreter used to execute Python monitor scripts.

    In a frozen build we must never return sys.executable: that is the Zhigeng
    executable itself, so it would recursively launch the app instead of running
    the monitor. Use the bundled Python runtime, then a system Python if present.
    """
    override = os.environ.get("ZHIGENG_PYTHON", "").strip()
    if override:
        return override
    if not is_frozen():
        return sys.executable
    bundled = bundled_python()
    if bundled is not None:
        return str(bundled)
    return (
        shutil.which("python3")
        or shutil.which("python")
        or shutil.which("python.exe")
    )
