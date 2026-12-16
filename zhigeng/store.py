from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator


SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sources (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    version TEXT NOT NULL DEFAULT '1.0.0',
    runtime TEXT NOT NULL,
    entry TEXT NOT NULL,
    schedule TEXT NOT NULL,
    timeout_sec INTEGER NOT NULL DEFAULT 30,
    enabled INTEGER NOT NULL DEFAULT 1,
    manifest_json TEXT NOT NULL,
    config_json TEXT NOT NULL DEFAULT '{}',
    secrets_json TEXT NOT NULL DEFAULT '{}',
    channel_ids_json TEXT NOT NULL DEFAULT '[]',
    dedupe_window_min INTEGER NOT NULL DEFAULT 720,
    state_json TEXT NOT NULL DEFAULT '{}',
    next_run_at TEXT,
    last_run_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS runs (
    id TEXT PRIMARY KEY,
    source_id TEXT NOT NULL,
    trigger TEXT NOT NULL,
    status TEXT NOT NULL,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    duration_ms INTEGER,
    summary TEXT,
    error TEXT,
    warnings TEXT,
    notifications_sent INTEGER NOT NULL DEFAULT 0,
    notifications_skipped INTEGER NOT NULL DEFAULT 0,
    stdout TEXT,
    stderr TEXT,
    FOREIGN KEY(source_id) REFERENCES sources(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_runs_source_started ON runs(source_id, started_at DESC);

CREATE TABLE IF NOT EXISTS notifications (
    id TEXT PRIMARY KEY,
    source_id TEXT NOT NULL,
    title TEXT NOT NULL,
    body TEXT NOT NULL DEFAULT '',
    url TEXT NOT NULL DEFAULT '',
    priority TEXT NOT NULL DEFAULT 'normal',
    tags_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL,
    read INTEGER NOT NULL DEFAULT 0,
    fingerprint TEXT NOT NULL,
    dedupe_key TEXT NOT NULL,
    deliveries_json TEXT NOT NULL DEFAULT '[]',
    FOREIGN KEY(source_id) REFERENCES sources(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_notifications_created ON notifications(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_notifications_dedupe ON notifications(source_id, dedupe_key, created_at DESC);

CREATE TABLE IF NOT EXISTS channels (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    type TEXT NOT NULL,
    config_json TEXT NOT NULL DEFAULT '{}',
    enabled INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
"""


def _loads(text: str | None, default: Any) -> Any:
    if not text:
        return default
    try:
        return json.loads(text)
    except (TypeError, ValueError):
        return default


class Store:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @contextmanager
    def _conn(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.path, timeout=15.0)
        connection.row_factory = sqlite3.Row
        try:
            connection.execute("PRAGMA foreign_keys = ON")
            connection.execute("PRAGMA busy_timeout = 15000")
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _init_schema(self) -> None:
        with self._conn() as connection:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.executescript(SCHEMA)

    # ------------------------------------------------------------------ settings
    def get_setting(self, key: str, default: Any = None) -> Any:
        with self._conn() as connection:
            row = connection.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        if row is None:
            return default
        return _loads(row["value"], default)

    def set_setting(self, key: str, value: Any) -> None:
        with self._conn() as connection:
            connection.execute(
                "INSERT INTO settings(key, value) VALUES(?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, json.dumps(value, ensure_ascii=False)),
            )

    def delete_setting(self, key: str) -> None:
        with self._conn() as connection:
            connection.execute("DELETE FROM settings WHERE key = ?", (key,))

    # ------------------------------------------------------------------- sources
    @staticmethod
    def _decode_source(row: sqlite3.Row) -> dict[str, Any]:
        data = dict(row)
        data["manifest"] = _loads(data.pop("manifest_json", None), {})
        data["config"] = _loads(data.pop("config_json", None), {})
        data["secrets"] = _loads(data.pop("secrets_json", None), {})
        data["channel_ids"] = _loads(data.pop("channel_ids_json", None), [])
        data["state"] = _loads(data.pop("state_json", None), {})
        data["enabled"] = bool(data.get("enabled"))
        return data

    def insert_source(self, data: dict[str, Any]) -> None:
        with self._conn() as connection:
            connection.execute(
                """
                INSERT INTO sources(
                    id, name, description, version, runtime, entry, schedule, timeout_sec, enabled,
                    manifest_json, config_json, secrets_json, channel_ids_json, dedupe_window_min,
                    state_json, next_run_at, last_run_at, created_at, updated_at
                ) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    data["id"],
                    data["name"],
                    data.get("description", ""),
                    data.get("version", "1.0.0"),
                    data["runtime"],
                    data["entry"],
                    data["schedule"],
                    int(data.get("timeout_sec", 30)),
                    1 if data.get("enabled", True) else 0,
                    json.dumps(data["manifest"], ensure_ascii=False),
                    json.dumps(data.get("config", {}), ensure_ascii=False),
                    json.dumps(data.get("secrets", {}), ensure_ascii=False),
                    json.dumps(data.get("channel_ids", []), ensure_ascii=False),
                    int(data.get("dedupe_window_min", 720)),
                    json.dumps(data.get("state", {}), ensure_ascii=False),
                    data.get("next_run_at"),
                    data.get("last_run_at"),
                    data["created_at"],
                    data["updated_at"],
                ),
            )

    def get_source(self, source_id: str) -> dict[str, Any] | None:
        with self._conn() as connection:
            row = connection.execute("SELECT * FROM sources WHERE id = ?", (source_id,)).fetchone()
        return self._decode_source(row) if row else None

    def list_sources(self) -> list[dict[str, Any]]:
        with self._conn() as connection:
            rows = connection.execute("SELECT * FROM sources ORDER BY created_at DESC").fetchall()
        return [self._decode_source(row) for row in rows]

    def update_source(self, source_id: str, updates: dict[str, Any]) -> dict[str, Any] | None:
        allowed = {
            "enabled",
            "schedule",
            "config_json",
            "secrets_json",
            "channel_ids_json",
            "dedupe_window_min",
            "state_json",
            "next_run_at",
            "last_run_at",
            "updated_at",
        }
        fields = {key: value for key, value in updates.items() if key in allowed}
        if not fields:
            return self.get_source(source_id)
        sql = "UPDATE sources SET " + ", ".join(f"{key} = ?" for key in fields) + " WHERE id = ?"
        with self._conn() as connection:
            connection.execute(sql, (*fields.values(), source_id))
        return self.get_source(source_id)

    def delete_source(self, source_id: str) -> bool:
        with self._conn() as connection:
            cursor = connection.execute("DELETE FROM sources WHERE id = ?", (source_id,))
            return cursor.rowcount > 0

    def due_sources(self, now_iso: str) -> list[dict[str, Any]]:
        with self._conn() as connection:
            rows = connection.execute(
                "SELECT * FROM sources WHERE enabled = 1 AND next_run_at IS NOT NULL AND next_run_at <= ?",
                (now_iso,),
            ).fetchall()
        return [self._decode_source(row) for row in rows]

    def sources_without_next_run(self) -> list[dict[str, Any]]:
        with self._conn() as connection:
            rows = connection.execute(
                "SELECT * FROM sources WHERE enabled = 1 AND next_run_at IS NULL"
            ).fetchall()
        return [self._decode_source(row) for row in rows]

    # ---------------------------------------------------------------------- runs
    def create_run(self, run_id: str, source_id: str, trigger: str, started_at: str) -> None:
        with self._conn() as connection:
            connection.execute(
                "INSERT INTO runs(id, source_id, trigger, status, started_at) "
                "VALUES(?, ?, ?, 'running', ?)",
                (run_id, source_id, trigger, started_at),
            )

    def finish_run(
        self,
        run_id: str,
        *,
        finished_at: str,
        status: str,
        duration_ms: int,
        summary: str | None,
        error: str | None,
        warnings: str | None,
        notifications_sent: int,
        notifications_skipped: int,
        stdout: str | None,
        stderr: str | None,
    ) -> None:
        with self._conn() as connection:
            connection.execute(
                """
                UPDATE runs SET
                    finished_at = ?, status = ?, duration_ms = ?, summary = ?, error = ?, warnings = ?,
                    notifications_sent = ?, notifications_skipped = ?, stdout = ?, stderr = ?
                WHERE id = ?
                """,
                (
                    finished_at,
                    status,
                    duration_ms,
                    summary,
                    error,
                    warnings,
                    notifications_sent,
                    notifications_skipped,
                    stdout,
                    stderr,
                    run_id,
                ),
            )

    def _decode_run(self, row: sqlite3.Row) -> dict[str, Any]:
        return dict(row)

    def get_run(self, run_id: str) -> dict[str, Any] | None:
        with self._conn() as connection:
            row = connection.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
        return self._decode_run(row) if row else None

    def latest_run(self, source_id: str) -> dict[str, Any] | None:
        with self._conn() as connection:
            row = connection.execute(
                "SELECT * FROM runs WHERE source_id = ? ORDER BY started_at DESC, rowid DESC LIMIT 1",
                (source_id,),
            ).fetchone()
        return self._decode_run(row) if row else None

    def list_runs(self, source_id: str, limit: int = 20) -> list[dict[str, Any]]:
        with self._conn() as connection:
            rows = connection.execute(
                "SELECT * FROM runs WHERE source_id = ? ORDER BY started_at DESC, rowid DESC LIMIT ?",
                (source_id, max(1, min(int(limit), 100))),
            ).fetchall()
        return [self._decode_run(row) for row in rows]

    def mark_stale_runs(self, finished_at: str, message: str) -> int:
        with self._conn() as connection:
            cursor = connection.execute(
                "UPDATE runs SET status = 'error', finished_at = ?, error = ? WHERE status = 'running'",
                (finished_at, message),
            )
            return cursor.rowcount

    # ------------------------------------------------------------- notifications
    @staticmethod
    def _decode_notification(row: sqlite3.Row) -> dict[str, Any]:
        data = dict(row)
        data["tags"] = _loads(data.pop("tags_json", None), [])
        data["deliveries"] = _loads(data.pop("deliveries_json", None), [])
        data["read"] = bool(data.get("read"))
        return data

    def insert_notification(self, data: dict[str, Any]) -> None:
        with self._conn() as connection:
            connection.execute(
                """
                INSERT INTO notifications(
                    id, source_id, title, body, url, priority, tags_json, created_at, read,
                    fingerprint, dedupe_key, deliveries_json
                ) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    data["id"],
                    data["source_id"],
                    data["title"],
                    data.get("body", ""),
                    data.get("url", ""),
                    data.get("priority", "normal"),
                    json.dumps(data.get("tags", []), ensure_ascii=False),
                    data["created_at"],
                    1 if data.get("read") else 0,
                    data["fingerprint"],
                    data["dedupe_key"],
                    json.dumps(data.get("deliveries", []), ensure_ascii=False),
                ),
            )

    def find_recent_duplicate(self, source_id: str, dedupe_key: str, since_iso: str) -> str | None:
        with self._conn() as connection:
            row = connection.execute(
                "SELECT id FROM notifications WHERE source_id = ? AND dedupe_key = ? AND created_at >= ? "
                "ORDER BY created_at DESC LIMIT 1",
                (source_id, dedupe_key, since_iso),
            ).fetchone()
        return str(row["id"]) if row else None

    def update_notification_deliveries(self, notification_id: str, deliveries: list[dict[str, Any]]) -> None:
        with self._conn() as connection:
            connection.execute(
                "UPDATE notifications SET deliveries_json = ? WHERE id = ?",
                (json.dumps(deliveries, ensure_ascii=False), notification_id),
            )

    def list_notifications(self, limit: int = 100) -> list[dict[str, Any]]:
        with self._conn() as connection:
            rows = connection.execute(
                """
                SELECT n.*, s.name AS source_name
                FROM notifications n JOIN sources s ON s.id = n.source_id
                ORDER BY n.created_at DESC, n.rowid DESC LIMIT ?
                """,
                (max(1, min(int(limit), 500)),),
            ).fetchall()
        return [self._decode_notification(row) for row in rows]

    def mark_notification_read(self, notification_id: str, read: bool = True) -> bool:
        with self._conn() as connection:
            cursor = connection.execute(
                "UPDATE notifications SET read = ? WHERE id = ?",
                (1 if read else 0, notification_id),
            )
            return cursor.rowcount > 0

    def mark_all_read(self) -> int:
        with self._conn() as connection:
            cursor = connection.execute("UPDATE notifications SET read = 1 WHERE read = 0")
            return cursor.rowcount

    def unread_count(self) -> int:
        with self._conn() as connection:
            row = connection.execute("SELECT COUNT(*) AS count FROM notifications WHERE read = 0").fetchone()
        return int(row["count"])

    # ------------------------------------------------------------------ channels
    @staticmethod
    def _decode_channel(row: sqlite3.Row) -> dict[str, Any]:
        data = dict(row)
        data["config"] = _loads(data.pop("config_json", None), {})
        data["enabled"] = bool(data.get("enabled"))
        return data

    def insert_channel(self, data: dict[str, Any]) -> None:
        with self._conn() as connection:
            connection.execute(
                "INSERT INTO channels(id, name, type, config_json, enabled, created_at, updated_at) "
                "VALUES(?, ?, ?, ?, ?, ?, ?)",
                (
                    data["id"],
                    data["name"],
                    data["type"],
                    json.dumps(data["config"], ensure_ascii=False),
                    1 if data.get("enabled", True) else 0,
                    data["created_at"],
                    data["updated_at"],
                ),
            )

    def get_channel(self, channel_id: str) -> dict[str, Any] | None:
        with self._conn() as connection:
            row = connection.execute("SELECT * FROM channels WHERE id = ?", (channel_id,)).fetchone()
        return self._decode_channel(row) if row else None

    def list_channels(self) -> list[dict[str, Any]]:
        with self._conn() as connection:
            rows = connection.execute("SELECT * FROM channels ORDER BY created_at ASC").fetchall()
        return [self._decode_channel(row) for row in rows]

    def update_channel(self, channel_id: str, updates: dict[str, Any]) -> dict[str, Any] | None:
        allowed = {"name", "config_json", "enabled", "updated_at"}
        fields = {key: value for key, value in updates.items() if key in allowed}
        if not fields:
            return self.get_channel(channel_id)
        sql = "UPDATE channels SET " + ", ".join(f"{key} = ?" for key in fields) + " WHERE id = ?"
        with self._conn() as connection:
            connection.execute(sql, (*fields.values(), channel_id))
        return self.get_channel(channel_id)

    def delete_channel(self, channel_id: str) -> bool:
        with self._conn() as connection:
            cursor = connection.execute("DELETE FROM channels WHERE id = ?", (channel_id,))
            return cursor.rowcount > 0
