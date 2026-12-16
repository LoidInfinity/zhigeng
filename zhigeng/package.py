from __future__ import annotations

import io
import json
import re
import zipfile
from pathlib import Path, PurePosixPath
from typing import Any

from .cron import CronError, describe_cron, validate_cron

MAX_ZIP_BYTES = 5 * 1024 * 1024
MAX_UNCOMPRESSED_BYTES = 8 * 1024 * 1024
MAX_FILES = 80
MAX_FILE_BYTES = 512 * 1024
MAX_MANIFEST_BYTES = 64 * 1024

SOURCE_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,48}$")
ALLOWED_RUNTIMES = {"python", "node"}
PRIORITIES = {"low", "normal", "high", "urgent"}


class PackageError(ValueError):
    pass


def normalize_package_path(name: str) -> str:
    if not isinstance(name, str):
        raise PackageError("包内文件名必须是字符串")
    candidate = name.replace("\\", "/").strip()
    while candidate.startswith("./"):
        candidate = candidate[2:]
    if not candidate or candidate in (".", "./"):
        raise PackageError("包内存在空文件名")
    if candidate.startswith("/") or re.match(r"^[A-Za-z]:", candidate):
        raise PackageError(f"包内不允许绝对路径：{name}")
    path = PurePosixPath(candidate)
    if any(part in ("", "..") for part in path.parts):
        raise PackageError(f"包内路径不允许包含 ..：{name}")
    if any(part == "." for part in path.parts):
        raise PackageError(f"包内路径格式错误：{name}")
    if any(ord(ch) < 32 for ch in candidate):
        raise PackageError("包内文件名包含控制字符")
    return path.as_posix()


def validate_manifest(raw_manifest: Any) -> dict[str, Any]:
    if not isinstance(raw_manifest, dict):
        raise PackageError("notify.json 必须是一个 JSON 对象")
    manifest: dict[str, Any] = dict(raw_manifest)
    source_id = str(manifest.get("id") or "").strip()
    if not SOURCE_ID_RE.fullmatch(source_id):
        raise PackageError("manifest.id 必须为 2-49 位小写字母、数字或连字符，且以字母或数字开头")
    name = str(manifest.get("name") or "").strip()
    if not name:
        raise PackageError("manifest.name 不能为空")
    if len(name) > 80:
        raise PackageError("manifest.name 不能超过 80 个字符")
    runtime = str(manifest.get("runtime") or "").strip().lower()
    if runtime not in ALLOWED_RUNTIMES:
        raise PackageError("manifest.runtime 只支持 python 或 node")
    entry = normalize_package_path(str(manifest.get("entry") or "").strip())
    suffix = PurePosixPath(entry).suffix.lower()
    if runtime == "python" and suffix != ".py":
        raise PackageError("Python 脚本入口必须是 .py 文件")
    if runtime == "node" and suffix not in (".js", ".mjs", ".cjs"):
        raise PackageError("Node 脚本入口必须是 .js / .mjs / .cjs 文件")
    schedule = str(manifest.get("schedule") or "").strip()
    try:
        validate_cron(schedule)
    except CronError as exc:
        raise PackageError(f"manifest.schedule 无效：{exc}") from exc
    try:
        timeout_sec = int(manifest.get("timeoutSec", 30))
    except (TypeError, ValueError) as exc:
        raise PackageError("manifest.timeoutSec 必须是整数") from exc
    if not 1 <= timeout_sec <= 300:
        raise PackageError("manifest.timeoutSec 必须在 1-300 秒之间")
    config = manifest.get("config", {})
    if config is None:
        config = {}
    if not isinstance(config, dict):
        raise PackageError("manifest.config 必须是 JSON 对象")
    secrets = manifest.get("secrets", [])
    if secrets is None:
        secrets = []
    if not isinstance(secrets, list) or any(not isinstance(item, str) for item in secrets):
        raise PackageError("manifest.secrets 必须是字符串数组")
    try:
        dedupe = int(manifest.get("dedupeWindowMin", 720))
    except (TypeError, ValueError) as exc:
        raise PackageError("manifest.dedupeWindowMin 必须是整数") from exc
    if not 0 <= dedupe <= 60 * 24 * 30:
        raise PackageError("manifest.dedupeWindowMin 必须在 0-43200 之间")
    manifest.update(
        {
            "id": source_id,
            "name": name,
            "runtime": runtime,
            "entry": entry,
            "schedule": schedule,
            "timeoutSec": timeout_sec,
            "config": config,
            "secrets": secrets,
            "dedupeWindowMin": dedupe,
            "version": str(manifest.get("version") or "1.0.0").strip()[:30],
            "description": str(manifest.get("description") or "").strip()[:500],
        }
    )
    return manifest


def files_from_zip(data: bytes) -> dict[str, bytes]:
    if not isinstance(data, (bytes, bytearray)):
        raise PackageError("ZIP 内容必须是二进制")
    if len(data) > MAX_ZIP_BYTES:
        raise PackageError(f"ZIP 不能超过 {MAX_ZIP_BYTES // (1024 * 1024)} MB")
    files: dict[str, bytes] = {}
    total = 0
    try:
        archive = zipfile.ZipFile(io.BytesIO(bytes(data)))
    except zipfile.BadZipFile as exc:
        raise PackageError("无法读取 ZIP 文件，请确认它是标准 .zip 压缩包") from exc
    with archive:
        infos = [info for info in archive.infolist() if not info.is_dir()]
        if not infos:
            raise PackageError("ZIP 压缩包是空的")
        if len(infos) > MAX_FILES:
            raise PackageError(f"包内文件数量不能超过 {MAX_FILES}")
        for info in infos:
            name = normalize_package_path(info.filename)
            if name in files:
                raise PackageError(f"包内有重复文件：{name}")
            unix_mode = (info.external_attr >> 16) & 0o170000
            if unix_mode == 0o120000:
                raise PackageError(f"包内不允许符号链接：{name}")
            if info.flag_bits & 0x1:
                raise PackageError(f"包内不允许加密条目：{name}")
            if info.file_size > MAX_FILE_BYTES:
                raise PackageError(f"单个文件过大：{name}")
            total += info.file_size
            if total > MAX_UNCOMPRESSED_BYTES:
                raise PackageError(f"解压后的总大小不能超过 {MAX_UNCOMPRESSED_BYTES // (1024 * 1024)} MB")
            try:
                content = archive.read(info)
            except (RuntimeError, zipfile.BadZipFile, NotImplementedError) as exc:
                raise PackageError(f"读取包内文件失败：{name}") from exc
            if len(content) > MAX_FILE_BYTES:
                raise PackageError(f"单个文件过大：{name}")
            files[name] = content
    return files


def files_from_mapping(mapping: Any) -> dict[str, bytes]:
    if not isinstance(mapping, dict):
        raise PackageError("files 必须是“文件名 -> 文本内容”的对象")
    if len(mapping) > MAX_FILES:
        raise PackageError(f"包内文件数量不能超过 {MAX_FILES}")
    files: dict[str, bytes] = {}
    total = 0
    for raw_name, raw_content in mapping.items():
        name = normalize_package_path(raw_name)
        if name in files:
            raise PackageError(f"包内有重复文件：{name}")
        if isinstance(raw_content, (dict, list)):
            content = json.dumps(raw_content, ensure_ascii=False, indent=2) if name == "notify.json" else None
            if content is None:
                raise PackageError(f"文件内容必须是字符串：{name}")
        elif isinstance(raw_content, str):
            content = raw_content
        else:
            raise PackageError(f"文件内容必须是字符串：{name}")
        encoded = content.encode("utf-8")
        if len(encoded) > MAX_FILE_BYTES:
            raise PackageError(f"单个文件过大：{name}")
        total += len(encoded)
        if total > MAX_UNCOMPRESSED_BYTES:
            raise PackageError("包的总大小超出限制")
        files[name] = encoded
    return files


def read_manifest(files: dict[str, bytes]) -> dict[str, Any]:
    raw = files.get("notify.json")
    if raw is None:
        raise PackageError("压缩包根目录缺少 notify.json")
    if len(raw) > MAX_MANIFEST_BYTES:
        raise PackageError("notify.json 过大")
    try:
        manifest = json.loads(raw.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise PackageError(f"notify.json 不是合法的 UTF-8 JSON：{exc}") from exc
    manifest = validate_manifest(manifest)
    if manifest["entry"] not in files:
        raise PackageError(f"入口脚本不存在：{manifest['entry']}")
    return manifest


def files_to_directory(files: dict[str, bytes], target: Path) -> None:
    target = Path(target)
    target.mkdir(parents=True, exist_ok=True)
    for name, content in files.items():
        normalized = normalize_package_path(name)
        destination = (target / normalized).resolve()
        if target.resolve() not in destination.parents:
            raise PackageError(f"非法文件路径：{name}")
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(content)


def directory_to_files(directory: Path, exclude: set[str] | None = None) -> dict[str, bytes]:
    root = Path(directory)
    files: dict[str, bytes] = {}
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(root).as_posix()
        if exclude and rel in exclude:
            continue
        files[rel] = path.read_bytes()
    return files


def files_to_zip(files: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name in sorted(files):
            archive.writestr(normalize_package_path(name), files[name])
    return buffer.getvalue()


def manifest_schedule_label(manifest: dict[str, Any]) -> str:
    return describe_cron(manifest.get("schedule", ""))
