from __future__ import annotations

import json
import logging
import os
import re
import shutil
import tempfile
import threading
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone, tzinfo
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from . import APP_NAME, __version__
from .ai import AIError, generate_package as ai_generate_package
from .ai import test_connection as ai_test_connection
from .channels import CHANNEL_TYPE_MAP, CHANNEL_TYPES, ChannelError, send_channel, test_notification
from .channels import validate_channel_config
from .cron import CronError, describe_cron, validate_cron
from .package import (
    PackageError,
    directory_to_files,
    files_from_mapping,
    files_from_zip,
    files_to_directory,
    files_to_zip,
    read_manifest,
    validate_manifest,
)
from .runner import (
    ScriptOutputError,
    build_context,
    notification_fingerprint,
    parse_script_output,
    run_script,
)
from .scheduler import Scheduler
from .store import Store
from .runtime_paths import resource_root
from .util import json_dumps, new_id, parse_iso, to_iso, truncate, utc_iso_now, utcnow

logger = logging.getLogger("zhigeng")

CRON_PRESETS = [
    {"label": "每 15 分钟", "cron": "*/15 * * * *"},
    {"label": "每 30 分钟", "cron": "*/30 * * * *"},
    {"label": "每小时整点", "cron": "0 * * * *"},
    {"label": "每 6 小时", "cron": "0 */6 * * *"},
    {"label": "每天 09:00", "cron": "0 9 * * *"},
    {"label": "工作日 15:10", "cron": "10 15 * * 1-5"},
    {"label": "每周一 09:00", "cron": "0 9 * * 1"},
]

TIMEZONE_CHOICES = [
    {"value": "Asia/Shanghai", "label": "北京时间（Asia/Shanghai）"},
    {"value": "Asia/Tokyo", "label": "东京（Asia/Tokyo）"},
    {"value": "Asia/Singapore", "label": "新加坡（Asia/Singapore）"},
    {"value": "Asia/Kolkata", "label": "印度（Asia/Kolkata）"},
    {"value": "Europe/London", "label": "伦敦（Europe/London）"},
    {"value": "Europe/Berlin", "label": "柏林（Europe/Berlin）"},
    {"value": "America/New_York", "label": "纽约（America/New_York）"},
    {"value": "America/Los_Angeles", "label": "洛杉矶（America/Los_Angeles）"},
    {"value": "UTC", "label": "UTC"},
]

_FIXED_OFFSET_FALLBACKS = {
    "Asia/Shanghai": 8,
    "Asia/Chongqing": 8,
    "Asia/Hong_Kong": 8,
    "Asia/Macau": 8,
    "Asia/Taipei": 8,
    "Asia/Singapore": 8,
    "Asia/Kuala_Lumpur": 8,
    "Asia/Manila": 8,
    "Asia/Tokyo": 9,
    "Asia/Seoul": 9,
    "Asia/Kolkata": 5.5,
    "Asia/Calcutta": 5.5,
    "Asia/Dubai": 4,
    "Europe/Moscow": 3,
    "UTC": 0,
    "Etc/UTC": 0,
    "Etc/GMT": 0,
}


class AppError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.message = message
        self.status = status


def zone_for(name: str) -> tzinfo:
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        if name in _FIXED_OFFSET_FALLBACKS:
            offset = timedelta(hours=_FIXED_OFFSET_FALLBACKS[name])
            return timezone(offset, name)
        raise AppError(
            f"找不到时区 {name}。请安装 Python 的 tzdata 包，或选择 Asia/Shanghai、UTC 等内置选项。"
        )


class App:
    def __init__(
        self,
        data_dir: str | Path,
        *,
        web_dir: str | Path | None = None,
        templates_dir: str | Path | None = None,
        start_scheduler: bool = True,
    ):
        project_root = resource_root()
        self.project_root = project_root
        self.data_dir = Path(data_dir).resolve()
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.web_dir = Path(web_dir).resolve() if web_dir else project_root / "web"
        self.templates_dir = (
            Path(templates_dir).resolve() if templates_dir else project_root / "templates"
        )
        self.packages_dir = self.data_dir / "packages"
        self.packages_dir.mkdir(parents=True, exist_ok=True)
        self.store = Store(self.data_dir / "zhigeng.db")
        self.started_at = utc_iso_now()
        self._shutdown = False

        self._locks_guard = threading.Lock()
        self._source_locks: dict[str, threading.Lock] = {}
        self._running_guard = threading.Lock()
        self._running: set[str] = set()

        stale = self.store.mark_stale_runs(utc_iso_now(), "应用重启导致检查中断")
        if stale:
            logger.warning("Marked %s interrupted run(s) as failed", stale)
        self._init_settings()
        self._templates = self._load_templates()
        self._ensure_next_runs()

        max_workers = 1 if os.environ.get("ZHIGENG_ANDROID") == "1" else 4
        self._executor = ThreadPoolExecutor(
            max_workers=max_workers, thread_name_prefix="zhigeng-run"
        )
        self.scheduler = Scheduler(self) if start_scheduler else None
        if self.scheduler:
            self.scheduler.start()

    # ---------------------------------------------------------------- lifecycle
    def shutdown(self, wait: bool = True) -> None:
        self._shutdown = True
        if self.scheduler:
            self.scheduler.stop()
            if wait and self.scheduler.is_alive():
                self.scheduler.join(timeout=10)
        self._executor.shutdown(wait=wait, cancel_futures=True)

    def _init_settings(self) -> None:
        timezone_name = self.store.get_setting("timezone")
        if not timezone_name:
            timezone_name = os.environ.get("ZHIGENG_TZ") or "Asia/Shanghai"
            try:
                zone_for(str(timezone_name))
            except AppError:
                logger.warning("Unknown ZHIGENG_TZ %s, falling back to Asia/Shanghai", timezone_name)
                timezone_name = "Asia/Shanghai"
            self.store.set_setting("timezone", timezone_name)
        else:
            try:
                zone_for(str(timezone_name))
            except AppError:
                logger.warning("Stored timezone %s is unavailable, falling back to UTC", timezone_name)
                self.store.set_setting("timezone", "UTC")
        if self.store.get_setting("ai") is None:
            self.store.set_setting("ai", {})

    def timezone_name(self) -> str:
        return str(self.store.get_setting("timezone", "Asia/Shanghai"))

    def tz(self) -> tzinfo:
        return zone_for(self.timezone_name())

    def _load_templates(self) -> list[dict[str, Any]]:
        templates: list[dict[str, Any]] = []
        if not self.templates_dir.is_dir():
            return templates
        wanted_order = {"github-status": 0, "openai-status": 1, "codex-reset": 2, "stock-close": 3}
        for directory in sorted(self.templates_dir.iterdir(), key=lambda p: p.name):
            if not directory.is_dir() or not (directory / "notify.json").is_file():
                continue
            try:
                files = directory_to_files(directory)
                manifest = read_manifest(files)
                files["notify.json"] = json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8")
                templates.append({"manifest": manifest, "files": files})
            except (PackageError, OSError) as exc:
                logger.warning("Skipping invalid template %s: %s", directory.name, exc)
        templates.sort(key=lambda item: (wanted_order.get(item["manifest"]["id"], 99), item["manifest"]["id"]))
        return templates

    def _ensure_next_runs(self) -> None:
        now = utcnow()
        for source in self.store.sources_without_next_run():
            try:
                self._set_next_run(source, now)
            except (CronError, AppError) as exc:
                logger.error("Cannot schedule source %s: %s", source["id"], exc)

    # --------------------------------------------------------------- scheduling
    @staticmethod
    def _future_iso(schedule: str, after_local: datetime) -> str:
        expression = validate_cron(schedule)
        next_local = expression.next_after(after_local)
        return to_iso(next_local.astimezone(timezone.utc))  # type: ignore[return-value]

    def _set_next_run(self, source: dict[str, Any], now_utc: datetime | None = None) -> None:
        now_utc = now_utc or utcnow()
        if not source["enabled"]:
            next_iso = None
        else:
            next_iso = self._future_iso(source["schedule"], now_utc.astimezone(self.tz()))
        self.store.update_source(
            source["id"],
            {"next_run_at": next_iso, "updated_at": to_iso(now_utc)},
        )

    def scheduler_tick(self) -> int:
        if self._shutdown:
            return 0
        now = utcnow()
        now_iso = to_iso(now)
        started = 0
        for source in self.store.due_sources(now_iso or ""):
            # Advance first so a failing or slow script cannot cause a tight retry loop.
            try:
                self._set_next_run(source, now)
            except Exception:  # noqa: BLE001
                logger.exception("Failed to advance schedule for %s", source["id"])
                self.store.update_source(source["id"], {"next_run_at": None, "updated_at": now_iso})
            if self.run_source_background(source["id"], trigger="schedule"):
                started += 1
        return started

    def refresh_schedules(self) -> None:
        now = utcnow()
        for source in self.store.list_sources():
            self._set_next_run(source, now)

    # ----------------------------------------------------------- source locking
    def _source_lock(self, source_id: str) -> threading.Lock:
        with self._locks_guard:
            return self._source_locks.setdefault(source_id, threading.Lock())

    def _mark_running(self, source_id: str, value: bool) -> None:
        with self._running_guard:
            if value:
                self._running.add(source_id)
            else:
                self._running.discard(source_id)

    def is_running(self, source_id: str) -> bool:
        with self._running_guard:
            return source_id in self._running

    def running_source_ids(self) -> list[str]:
        with self._running_guard:
            return sorted(self._running)

    # --------------------------------------------------------- serialization
    @staticmethod
    def _serialize_run(run: dict[str, Any] | None, include_logs: bool = False) -> dict[str, Any] | None:
        if not run:
            return None
        data = {
            "id": run["id"],
            "sourceId": run["source_id"],
            "trigger": run["trigger"],
            "status": run["status"],
            "startedAt": run["started_at"],
            "finishedAt": run.get("finished_at"),
            "durationMs": run.get("duration_ms"),
            "summary": run.get("summary"),
            "error": run.get("error"),
            "warnings": run.get("warnings"),
            "notificationsSent": run.get("notifications_sent", 0),
            "notificationsSkipped": run.get("notifications_skipped", 0),
        }
        if include_logs:
            data["stdout"] = run.get("stdout")
            data["stderr"] = run.get("stderr")
        return data

    def _serialize_source(self, source: dict[str, Any], include_last_run: bool = True) -> dict[str, Any]:
        last_run = self.store.latest_run(source["id"]) if include_last_run else None
        return {
            "id": source["id"],
            "name": source["name"],
            "description": source["description"],
            "version": source["version"],
            "runtime": source["runtime"],
            "entry": source["entry"],
            "schedule": source["schedule"],
            "scheduleLabel": describe_cron(source["schedule"]),
            "timeoutSec": source["timeout_sec"],
            "enabled": source["enabled"],
            "config": source["config"],
            "secrets": source["secrets"],
            "channelIds": source["channel_ids"],
            "dedupeWindowMin": source["dedupe_window_min"],
            "nextRunAt": source["next_run_at"],
            "lastRunAt": source["last_run_at"],
            "createdAt": source["created_at"],
            "updatedAt": source["updated_at"],
            "running": self.is_running(source["id"]),
            "lastRun": self._serialize_run(last_run, include_logs=False),
            "manifest": source["manifest"],
        }

    @staticmethod
    def _serialize_notification(item: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": item["id"],
            "sourceId": item["source_id"],
            "sourceName": item.get("source_name", ""),
            "title": item["title"],
            "body": item["body"],
            "url": item["url"],
            "priority": item["priority"],
            "tags": item.get("tags") or [],
            "createdAt": item["created_at"],
            "read": item["read"],
            "deliveries": item.get("deliveries") or [],
        }

    @staticmethod
    def _serialize_channel(channel: dict[str, Any]) -> dict[str, Any]:
        meta = CHANNEL_TYPE_MAP.get(channel["type"], {})
        return {
            "id": channel["id"],
            "name": channel["name"],
            "type": channel["type"],
            "label": meta.get("label", channel["type"]),
            "config": channel["config"],
            "enabled": channel["enabled"],
            "createdAt": channel["created_at"],
            "updatedAt": channel["updated_at"],
        }

    def _template_list(self) -> list[dict[str, Any]]:
        installed = {source["id"] for source in self.store.list_sources()}
        result = []
        for template in self._templates:
            manifest = template["manifest"]
            result.append(
                {
                    "id": manifest["id"],
                    "name": manifest["name"],
                    "description": manifest["description"],
                    "schedule": manifest["schedule"],
                    "scheduleLabel": describe_cron(manifest["schedule"]),
                    "runtime": manifest["runtime"],
                    "version": manifest["version"],
                    "installed": manifest["id"] in installed,
                }
            )
        return result

    # -------------------------------------------------------------- AI settings
    def ai_settings(self) -> dict[str, Any]:
        saved = self.store.get_setting("ai", {}) or {}
        base_url = (
            saved.get("baseUrl")
            or os.environ.get("ZHIGENG_AI_BASE_URL")
            or "https://api.deepseek.com/v1"
        )
        model = saved.get("model") or os.environ.get("ZHIGENG_AI_MODEL") or "deepseek-chat"
        api_key = saved.get("apiKey") or os.environ.get("ZHIGENG_AI_API_KEY") or ""
        return {"baseUrl": str(base_url), "model": str(model), "apiKey": str(api_key)}

    def ai_public_settings(self) -> dict[str, Any]:
        saved = self.store.get_setting("ai", {}) or {}
        settings = self.ai_settings()
        env_key = bool(os.environ.get("ZHIGENG_AI_API_KEY"))
        return {
            "baseUrl": settings["baseUrl"],
            "model": settings["model"],
            "apiKeySet": bool(settings["apiKey"]),
            "usingEnvKey": bool(env_key and not saved.get("apiKey")),
            "configured": bool(settings["apiKey"]),
        }

    def update_ai_settings(self, payload: dict[str, Any]) -> dict[str, Any]:
        saved = self.store.get_setting("ai", {}) or {}
        if "baseUrl" in payload:
            base_url = str(payload.get("baseUrl") or "").strip().rstrip("/")
            if len(base_url) > 400:
                raise AppError("API Base URL 过长")
            if not base_url:
                raise AppError("API Base URL 不能为空")
            parsed = urllib.parse.urlparse(base_url)
            if parsed.scheme not in ("http", "https") or not parsed.netloc:
                raise AppError("API Base URL 必须是 http(s) 地址")
            saved["baseUrl"] = base_url
        if "model" in payload:
            model = str(payload.get("model") or "").strip()
            if not model or len(model) > 120:
                raise AppError("模型名称不能为空，且不能超过 120 个字符")
            saved["model"] = model
        if payload.get("clearApiKey"):
            saved.pop("apiKey", None)
        elif payload.get("apiKey"):
            api_key = str(payload["apiKey"]).strip()
            if len(api_key) > 500:
                raise AppError("API Key 过长")
            saved["apiKey"] = api_key
        self.store.set_setting("ai", saved)
        return self.ai_public_settings()

    def ai_generate(self, prompt: str, schedule: str) -> dict[str, Any]:
        prompt = (prompt or "").strip()
        if len(prompt) < 2:
            raise AppError("请描述你想监控什么")
        if len(prompt) > 6000:
            raise AppError("需求描述不能超过 6000 个字符")
        schedule = (schedule or "").strip()
        try:
            validate_cron(schedule)
        except CronError as exc:
            raise AppError(f"检查频率无效：{exc}") from exc
        settings = self.ai_settings()
        if not settings["apiKey"]:
            raise AppError("还没有配置 AI API Key，请先到“设置”里填写", 409)
        existing_ids = [source["id"] for source in self.store.list_sources()]
        try:
            result = ai_generate_package(
                settings,
                prompt,
                schedule,
                timezone=self.timezone_name(),
                existing_ids=existing_ids,
            )
        except AIError as exc:
            raise AppError(str(exc), 502) from exc
        manifest = result["manifest"]
        if manifest["id"] in existing_ids:
            base = manifest["id"][:44]
            counter = 2
            candidate = f"{base}-{counter}"
            while candidate in existing_ids:
                counter += 1
                candidate = f"{base}-{counter}"
            manifest = dict(manifest, id=candidate)
            files = dict(result["files"])
            files["notify.json"] = json.dumps(manifest, ensure_ascii=False, indent=2)
            result = {"summary": result["summary"], "files": files, "manifest": manifest}
        result["scheduleLabel"] = describe_cron(manifest["schedule"])
        return result

    def ai_test(self) -> str:
        try:
            return ai_test_connection(self.ai_settings())
        except AIError as exc:
            raise AppError(str(exc), 502) from exc

    # --------------------------------------------------------------- timezone
    def set_timezone(self, value: str) -> str:
        name = str(value or "").strip()
        if not name:
            raise AppError("时区不能为空")
        zone_for(name)
        self.store.set_setting("timezone", name)
        self.refresh_schedules()
        return name

    # ------------------------------------------------------------------ install
    def _install_files(self, files: dict[str, bytes]) -> dict[str, Any]:
        try:
            manifest = read_manifest(files)
        except PackageError as exc:
            raise AppError(str(exc)) from exc
        if os.environ.get("ZHIGENG_ANDROID") == "1" and manifest["runtime"] != "python":
            raise AppError("Android 版暂不支持 Node.js 监控脚本，请使用 Python 脚本")
        source_id = manifest["id"]
        if self.store.get_source(source_id):
            raise AppError(f"监控 ID “{source_id}” 已存在，请删除原监控或修改新包里的 id", 409)
        target = (self.packages_dir / source_id).resolve()
        if self.packages_dir.resolve() not in target.parents:
            raise AppError("监控 ID 路径无效")
        temp_dir: str | None = None
        replaced = False
        try:
            temp_dir = tempfile.mkdtemp(prefix=".install-", dir=self.packages_dir)
            files_to_directory(files, Path(temp_dir))
            if target.exists():
                # Only reached when the database has no source with this id; treat it as a stale dir.
                shutil.rmtree(target)
            os.replace(temp_dir, target)
            temp_dir = None
            replaced = True
            now = utcnow()
            now_iso = to_iso(now)
            next_iso = self._future_iso(manifest["schedule"], now.astimezone(self.tz()))
            source = {
                "id": source_id,
                "name": manifest["name"],
                "description": manifest["description"],
                "version": manifest["version"],
                "runtime": manifest["runtime"],
                "entry": manifest["entry"],
                "schedule": manifest["schedule"],
                "timeout_sec": manifest["timeoutSec"],
                "enabled": True,
                "manifest": manifest,
                "config": manifest["config"],
                "secrets": {},
                "channel_ids": [],
                "dedupe_window_min": manifest["dedupeWindowMin"],
                "state": {},
                "next_run_at": next_iso,
                "last_run_at": None,
                "created_at": now_iso,
                "updated_at": now_iso,
            }
            try:
                self.store.insert_source(source)
            except Exception:
                shutil.rmtree(target, ignore_errors=True)
                raise
        except AppError:
            raise
        except (PackageError, OSError) as exc:
            raise AppError(f"安装脚本包失败：{exc}") from exc
        finally:
            if temp_dir and Path(temp_dir).exists():
                shutil.rmtree(temp_dir, ignore_errors=True)
            if replaced and not self.store.get_source(source_id):
                shutil.rmtree(target, ignore_errors=True)
        return self.store.get_source(source_id)  # type: ignore[return-value]

    def install_files(self, mapping: Any) -> dict[str, Any]:
        try:
            files = files_from_mapping(mapping)
        except PackageError as exc:
            raise AppError(str(exc)) from exc
        return self._install_files(files)

    def install_zip(self, data: bytes) -> dict[str, Any]:
        try:
            files = files_from_zip(data)
        except PackageError as exc:
            raise AppError(str(exc)) from exc
        return self._install_files(files)

    def install_template(self, template_id: str) -> dict[str, Any]:
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,48}", template_id or ""):
            raise AppError("模板 ID 无效")
        template = next(
            (item for item in self._templates if item["manifest"]["id"] == template_id), None
        )
        if not template:
            raise AppError("找不到这个模板", 404)
        return self._install_files(dict(template["files"]))

    def template_download(self, template_id: str) -> tuple[str, bytes]:
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,48}", template_id or ""):
            raise AppError("模板 ID 无效")
        template = next(
            (item for item in self._templates if item["manifest"]["id"] == template_id), None
        )
        if not template:
            raise AppError("找不到这个模板", 404)
        return f"{template_id}.zip", files_to_zip(template["files"])

    def package_download(self, source_id: str) -> tuple[str, bytes]:
        source = self.store.get_source(source_id)
        if not source:
            raise AppError("监控不存在", 404)
        directory = self.packages_dir / source_id
        if not directory.is_dir():
            raise AppError("脚本包目录不存在", 404)
        files = {
            name: content
            for name, content in directory_to_files(directory).items()
            if "__pycache__" not in name.split("/") and not name.endswith(".pyc")
        }
        return f"{source_id}.zip", files_to_zip(files)

    # ---------------------------------------------------------------- sources
    def update_source(self, source_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        source = self.store.get_source(source_id)
        if not source:
            raise AppError("监控不存在", 404)
        updates: dict[str, Any] = {}
        now = utcnow()
        now_iso = to_iso(now)
        schedule_changed = False
        enabled_changed = False
        if "schedule" in payload:
            schedule = str(payload.get("schedule") or "").strip()
            try:
                validate_cron(schedule)
            except CronError as exc:
                raise AppError(f"检查频率无效：{exc}") from exc
            if schedule != source["schedule"]:
                updates["schedule"] = schedule
                schedule_changed = True
        if "enabled" in payload:
            new_enabled = bool(payload.get("enabled"))
            if new_enabled != source["enabled"]:
                updates["enabled"] = 1 if new_enabled else 0
                enabled_changed = True
        if "config" in payload:
            config = payload.get("config")
            if not isinstance(config, dict):
                raise AppError("config 必须是 JSON 对象")
            updates["config_json"] = json.dumps(config, ensure_ascii=False)
        if "secrets" in payload:
            secrets = payload.get("secrets")
            if not isinstance(secrets, dict):
                raise AppError("secrets 必须是 JSON 对象")
            updates["secrets_json"] = json.dumps(secrets, ensure_ascii=False)
        if "channelIds" in payload:
            raw_ids = payload.get("channelIds")
            if not isinstance(raw_ids, list) or any(not isinstance(item, str) for item in raw_ids):
                raise AppError("channelIds 必须是字符串数组")
            known = {channel["id"] for channel in self.store.list_channels()}
            channel_ids = []
            for item in raw_ids:
                if item not in known:
                    raise AppError("选择了一个不存在的推送渠道")
                if item not in channel_ids:
                    channel_ids.append(item)
            updates["channel_ids_json"] = json.dumps(channel_ids, ensure_ascii=False)
        if "dedupeWindowMin" in payload:
            try:
                window = int(payload.get("dedupeWindowMin"))
            except (TypeError, ValueError) as exc:
                raise AppError("重复通知抑制时间必须是整数分钟") from exc
            if not 0 <= window <= 43200:
                raise AppError("重复通知抑制时间必须在 0-43200 分钟之间")
            updates["dedupe_window_min"] = window
        enabled_after = bool(updates.get("enabled", 1 if source["enabled"] else 0))
        schedule_after = updates.get("schedule", source["schedule"])
        if not enabled_after:
            updates["next_run_at"] = None
        elif schedule_changed or enabled_changed or source["next_run_at"] is None:
            updates["next_run_at"] = self._future_iso(schedule_after, now.astimezone(self.tz()))
        updates["updated_at"] = now_iso
        self.store.update_source(source_id, updates)
        return self.store.get_source(source_id)  # type: ignore[return-value]

    def delete_source(self, source_id: str) -> None:
        if not self.store.get_source(source_id):
            raise AppError("监控不存在", 404)
        lock = self._source_lock(source_id)
        if not lock.acquire(blocking=False):
            raise AppError("这个监控正在检查中，请等它结束后再删除", 409)
        try:
            self.store.delete_source(source_id)
            directory = (self.packages_dir / source_id).resolve()
            if self.packages_dir.resolve() in directory.parents and directory.exists():
                shutil.rmtree(directory)
        finally:
            lock.release()

    def source_runs(self, source_id: str, limit: int = 20) -> list[dict[str, Any]]:
        if not self.store.get_source(source_id):
            raise AppError("监控不存在", 404)
        return [
            self._serialize_run(run, include_logs=True)  # type: ignore[misc]
            for run in self.store.list_runs(source_id, limit)
        ]

    # -------------------------------------------------------------------- runs
    def _fail_run(
        self,
        run_id: str,
        source_id: str,
        *,
        status: str,
        duration_ms: int,
        error: str,
        stdout: str,
        stderr: str,
    ) -> None:
        now_iso = utc_iso_now()
        self.store.finish_run(
            run_id,
            finished_at=now_iso,
            status=status,
            duration_ms=duration_ms,
            summary=None,
            error=error,
            warnings=None,
            notifications_sent=0,
            notifications_skipped=0,
            stdout=truncate(stdout, 20000),
            stderr=truncate(stderr, 20000),
        )
        self.store.update_source(source_id, {"last_run_at": now_iso, "updated_at": now_iso})

    def _run_locked(self, source_id: str, trigger: str) -> dict[str, Any] | None:
        started = utcnow()
        started_iso = to_iso(started)
        run_id = new_id("run_")
        self.store.create_run(run_id, source_id, trigger, started_iso or "")
        source = self.store.get_source(source_id)
        if not source:
            self.store.finish_run(
                run_id,
                finished_at=utc_iso_now(),
                status="error",
                duration_ms=0,
                summary=None,
                error="监控在运行前已被删除",
                warnings=None,
                notifications_sent=0,
                notifications_skipped=0,
                stdout="",
                stderr="",
            )
            return self.store.get_run(run_id)
        stdout = ""
        stderr = ""
        try:
            context = build_context(source, started.astimezone(self.tz()).isoformat(timespec="seconds"))
            package_dir = self.packages_dir / source_id
            if not package_dir.is_dir():
                raise ScriptOutputError("脚本包目录不存在，请重新导入")
            result = run_script(package_dir, source["manifest"], context)
            stdout = result.get("stdout") or ""
            stderr = result.get("stderr") or ""
            if result["status"] != "success":
                self._fail_run(
                    run_id,
                    source_id,
                    status=result["status"],
                    duration_ms=result["duration_ms"],
                    error=result["error"] or "脚本运行失败",
                    stdout=stdout,
                    stderr=stderr,
                )
                return self.store.get_run(run_id)
            parsed = parse_script_output(stdout)
            sent = 0
            skipped = 0
            new_notifications: list[dict[str, Any]] = []
            channels = [channel for channel in self.store.list_channels() if channel["enabled"]]
            selected_channels = channels
            if source["channel_ids"]:
                selected_ids = set(source["channel_ids"])
                selected_channels = [channel for channel in channels if channel["id"] in selected_ids]
            now_iso = utc_iso_now()
            dedupe_window = int(source["dedupe_window_min"])
            for item in parsed["notifications"]:
                fingerprint = notification_fingerprint(source_id, item)
                dedupe_key = item.get("dedupeKey") or fingerprint
                if dedupe_window > 0:
                    threshold = to_iso(utcnow() - timedelta(minutes=dedupe_window)) or ""
                    if self.store.find_recent_duplicate(source_id, dedupe_key, threshold):
                        skipped += 1
                        continue
                notification = {
                    "id": new_id("ntf_"),
                    "source_id": source_id,
                    "source_name": source["name"],
                    "title": item["title"],
                    "body": item.get("body", ""),
                    "url": item.get("url", ""),
                    "priority": item.get("priority", "normal"),
                    "tags": item.get("tags", []),
                    "created_at": now_iso,
                    "read": False,
                    "fingerprint": fingerprint,
                    "dedupe_key": dedupe_key,
                    "deliveries": [],
                }
                self.store.insert_notification(notification)
                delivery_source = dict(
                    notification,
                    sourceName=source["name"],
                    sourceId=source_id,
                    createdAt=now_iso,
                )
                deliveries = []
                for channel in selected_channels:
                    delivery = send_channel(channel, delivery_source)
                    deliveries.append(delivery)
                if deliveries:
                    self.store.update_notification_deliveries(notification["id"], deliveries)
                    notification["deliveries"] = deliveries
                sent += 1
                new_notifications.append(notification)
            state_values: dict[str, Any] = {}
            if parsed["state"] is not None:
                state_values["state_json"] = json.dumps(parsed["state"], ensure_ascii=False)
            now_finished = utc_iso_now()
            state_values.update({"last_run_at": now_finished, "updated_at": now_finished})
            self.store.update_source(source_id, state_values)
            summary = parsed["summary"]
            if not summary:
                if sent == 0 and skipped == 0:
                    summary = "没有新变化"
                elif sent == 0:
                    summary = f"跳过 {skipped} 条重复通知"
                elif skipped:
                    summary = f"发送 {sent} 条通知，跳过 {skipped} 条重复"
                else:
                    summary = f"发送 {sent} 条通知"
            delivery_warnings = [
                f"{delivery.get('name') or delivery.get('type')} 推送失败：{delivery.get('error')}"
                for notification in new_notifications
                for delivery in notification["deliveries"]
                if not delivery.get("ok")
            ]
            warnings = "；".join(delivery_warnings) if delivery_warnings else None
            self.store.finish_run(
                run_id,
                finished_at=now_finished,
                status="success",
                duration_ms=result["duration_ms"],
                summary=truncate(summary, 500),
                error=None,
                warnings=warnings,
                notifications_sent=sent,
                notifications_skipped=skipped,
                stdout=truncate(stdout, 20000),
                stderr=truncate(stderr, 20000),
            )
            return self.store.get_run(run_id)
        except ScriptOutputError as exc:
            self._fail_run(
                run_id,
                source_id,
                status="error",
                duration_ms=int((utcnow() - started).total_seconds() * 1000),
                error=str(exc),
                stdout=stdout,
                stderr=stderr,
            )
            return self.store.get_run(run_id)
        except Exception as exc:  # noqa: BLE001 - a failed check must not kill the worker
            logger.exception("Unexpected failure while running source %s", source_id)
            self._fail_run(
                run_id,
                source_id,
                status="error",
                duration_ms=int((utcnow() - started).total_seconds() * 1000),
                error=f"内部错误：{type(exc).__name__}: {truncate(str(exc), 500)}",
                stdout=stdout,
                stderr=stderr,
            )
            return self.store.get_run(run_id)

    def run_source(self, source_id: str, trigger: str = "manual") -> dict[str, Any]:
        if not self.store.get_source(source_id):
            raise AppError("监控不存在", 404)
        lock = self._source_lock(source_id)
        if not lock.acquire(blocking=False):
            raise AppError("这个监控正在检查中，请稍候", 409)
        try:
            self._mark_running(source_id, True)
            run = self._run_locked(source_id, trigger)
            return self._serialize_run(run, include_logs=True)  # type: ignore[return-value]
        finally:
            self._mark_running(source_id, False)
            lock.release()

    def run_source_background(self, source_id: str, trigger: str = "schedule") -> bool:
        if self._shutdown:
            return False
        lock = self._source_lock(source_id)
        if not lock.acquire(blocking=False):
            return False
        self._mark_running(source_id, True)

        def job() -> None:
            try:
                self._run_locked(source_id, trigger)
            except Exception:  # noqa: BLE001
                logger.exception("Background run failed for source %s", source_id)
            finally:
                self._mark_running(source_id, False)
                lock.release()

        try:
            self._executor.submit(job)
        except RuntimeError:
            self._mark_running(source_id, False)
            lock.release()
            return False
        return True

    # ------------------------------------------------------------- notifications
    def mark_notification_read(self, notification_id: str, read: bool = True) -> None:
        if not self.store.mark_notification_read(notification_id, read):
            raise AppError("通知不存在", 404)

    def mark_all_read(self) -> int:
        return self.store.mark_all_read()

    # ------------------------------------------------------------------ channels
    def add_channel(self, payload: dict[str, Any]) -> dict[str, Any]:
        channel_type = str(payload.get("type") or "").strip()
        if channel_type not in CHANNEL_TYPE_MAP:
            raise AppError("不支持的推送渠道类型")
        try:
            config = validate_channel_config(channel_type, payload.get("config") or {})
        except ChannelError as exc:
            raise AppError(str(exc)) from exc
        name = str(payload.get("name") or "").strip() or CHANNEL_TYPE_MAP[channel_type]["label"]
        if len(name) > 80:
            raise AppError("渠道名称不能超过 80 个字符")
        now = utc_iso_now()
        data = {
            "id": new_id("ch_"),
            "name": name,
            "type": channel_type,
            "config": config,
            "enabled": bool(payload.get("enabled", True)),
            "created_at": now,
            "updated_at": now,
        }
        self.store.insert_channel(data)
        return self.store.get_channel(data["id"])  # type: ignore[return-value]

    def update_channel(self, channel_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        channel = self.store.get_channel(channel_id)
        if not channel:
            raise AppError("推送渠道不存在", 404)
        updates: dict[str, Any] = {}
        if "type" in payload and payload["type"] != channel["type"]:
            raise AppError("不支持修改渠道类型，请删除后重新添加")
        if "config" in payload:
            try:
                updates["config_json"] = json.dumps(
                    validate_channel_config(channel["type"], payload["config"] or {}),
                    ensure_ascii=False,
                )
            except ChannelError as exc:
                raise AppError(str(exc)) from exc
        if "name" in payload:
            name = str(payload.get("name") or "").strip()
            if not name or len(name) > 80:
                raise AppError("渠道名称不能为空，且不能超过 80 个字符")
            updates["name"] = name
        if "enabled" in payload:
            updates["enabled"] = 1 if payload.get("enabled") else 0
        updates["updated_at"] = utc_iso_now()
        self.store.update_channel(channel_id, updates)
        return self.store.get_channel(channel_id)  # type: ignore[return-value]

    def delete_channel(self, channel_id: str) -> None:
        if not self.store.delete_channel(channel_id):
            raise AppError("推送渠道不存在", 404)
        now = utc_iso_now()
        for source in self.store.list_sources():
            if channel_id in (source.get("channel_ids") or []):
                remaining = [item for item in source["channel_ids"] if item != channel_id]
                self.store.update_source(
                    source["id"],
                    {"channel_ids_json": json.dumps(remaining), "updated_at": now},
                )

    def test_channel(self, channel_id: str) -> dict[str, Any]:
        channel = self.store.get_channel(channel_id)
        if not channel:
            raise AppError("推送渠道不存在", 404)
        return send_channel(channel, test_notification(), test=True)

    # --------------------------------------------------------------------- state
    def state_payload(self) -> dict[str, Any]:
        sources = self.store.list_sources()
        notifications = self.store.list_notifications(100)
        channels = self.store.list_channels()
        return {
            "appName": APP_NAME,
            "version": __version__,
            "timezone": self.timezone_name(),
            "sources": [self._serialize_source(source) for source in sources],
            "notifications": [self._serialize_notification(item) for item in notifications],
            "unreadCount": self.store.unread_count(),
            "channels": [self._serialize_channel(channel) for channel in channels],
            "templates": self._template_list(),
            "ai": self.ai_public_settings(),
            "meta": {
                "channelTypes": CHANNEL_TYPES,
                "cronPresets": CRON_PRESETS,
                "timezones": TIMEZONE_CHOICES,
            },
            "now": utc_iso_now(),
        }
