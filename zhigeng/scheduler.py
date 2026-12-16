from __future__ import annotations

import logging
import threading
from typing import TYPE_CHECKING

if TYPE_CHECKING:  # pragma: no cover
    from .service import App

logger = logging.getLogger("zhigeng.scheduler")


class Scheduler(threading.Thread):
    """Small fixed-delay scheduler; due work is tracked by next_run_at in SQLite."""

    def __init__(self, app: "App", interval: float = 3.0):
        super().__init__(name="zhigeng-scheduler", daemon=True)
        self.app = app
        self.interval = interval
        self._stop_event = threading.Event()

    def run(self) -> None:
        while not self._stop_event.is_set():
            try:
                self.app.scheduler_tick()
            except Exception:  # noqa: BLE001 - keep the scheduler alive
                logger.exception("scheduler tick failed")
            self._stop_event.wait(self.interval)

    def stop(self) -> None:
        self._stop_event.set()
