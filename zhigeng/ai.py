from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from .package import PackageError, files_from_mapping, read_manifest, validate_manifest
from .util import truncate


class AIError(RuntimeError):
    pass


SYSTEM_PROMPT = """你是“知更”通知聚合器的监控脚本工程师。请根据用户需求，设计并编写一个可直接安装的监控脚本包。

【必须遵守的输出格式】
只输出一个 JSON 对象，不要输出 Markdown 代码围栏。结构必须是：
{
  "summary": "用一句简体中文说明这个监控会做什么",
  "files": {
    "notify.json": "一个 JSON 字符串",
    "check.py": "完整的脚本字符串（入口文件）"
  }
}
files 的键是包内相对路径，必须包含根目录 notify.json 和入口脚本；只能包含文本文件。

【notify.json 规范】
{
  "id": "2-49 位小写字母、数字和连字符，例如 github-release-watch",
  "name": "简短的中文名称",
  "version": "1.0.0",
  "description": "一句话说明",
  "runtime": "python" 或 "node",
  "entry": "check.py" 或 "check.js",
  "schedule": "用户指定的五段 cron",
  "timeoutSec": 30,
  "config": {},
  "secrets": [],
  "dedupeWindowMin": 720
}
优先使用 python（Python 3.11+，只允许标准库）。只有用户明确要求时才使用 node（只允许内置模块）。
schedule 使用五段 cron：分 时 日 月 周；运行时区是 $timezone。本次用户指定的 schedule 必须原样使用：$schedule。
已有的 source id 有：$existing_ids。请避免与它们重复。
用户的个性化参数（股票代码、仓库、网址、阈值等）必须放进 config，并在 notify.json 的 config 中给默认值；脚本从 ctx["config"] 读取，不要让用户改代码。
需要 API Key 时把名字放进 secrets，脚本从 ctx["secrets"] 读取；缺失时向 stderr 输出清楚的中文错误并以非零状态退出。只有确实需要时才声明密钥。

【脚本运行协议】
运行器通过环境变量 SIGNAL_CONTEXT 传入 JSON：
{
  "source": {"id": "..."},
  "config": {},
  "secrets": {},
  "state": {},
  "now": "当前时间 ISO 8601",
  "lastRunAt": "上次运行时间或 null"
}
脚本必须：
1. 只执行一次检查，不写死循环，不依赖包目录以外的本地文件。
2. 网络请求必须设置超时（建议 10-15 秒）和 User-Agent，只访问完成需求所必需的公开站点/API。
3. 成功后只向 stdout 输出一个 JSON 对象（调试信息写 stderr），结构：
{
  "notifications": [
    {"title": "标题", "body": "正文", "url": "https://...", "priority": "normal", "tags": ["..."], "dedupeKey": "事件指纹"}
  ],
  "state": {},
  "summary": "本次检查的一句话结果"
}
   notifications 可以为空数组；priority 只能是 low/normal/high/urgent；url 可以省略；title 必填，正文简洁。
4. 变化/事件型监控（宕机、恢复、新版本、新公告等）只在首次运行或有新变化时发通知；用 state 记住已通知的事件，避免每轮重复。首次运行可以发一条当前状态。没有新情况时 notifications 返回 []，但仍保存 state。恢复通知也要发送。
5. 定期报告型监控（如每天股价、每日摘要）每次运行都发一条报告；把日期或小时写进 dedupeKey，例如 stock:600519:2026-12-15。
6. 抓取失败、缺少配置或密钥、页面结构不符合预期时，向 stderr 输出清楚的中文错误并以非零状态退出；绝不编造数据，也绝不发送误导性的“正常”通知。
7. 不读取或上传本机文件、密钥到无关站点，不执行破坏性操作。
8. 单个脚本最多返回 10 条通知。

【脚本入口示例（Python，仅供参考）】
import json, os, sys, urllib.request

ctx = json.loads(os.environ.get("SIGNAL_CONTEXT", "{}"))
config = ctx.get("config", {})
state = ctx.get("state", {})
...
print(json.dumps({"notifications": notifications, "state": state, "summary": summary}, ensure_ascii=False))

【质量要求】
输出使用简体中文；金额、时间注明来源或时区；解析稳健，兼容字段缺失；不要添加需求之外的通知。
如果需求依赖账号私有数据且没有公开 API，脚本应明确要求在 config/secrets 中提供凭据或接口地址，并在缺失时给出说明，不要伪造接口。
优先使用稳定、无需登录的官方公开接口。
"""


def _field(value: Any, limit: int = 1200) -> str:
    return truncate(str(value) if value is not None else "", limit)


def _chat_completion(
    settings: dict[str, Any],
    messages: list[dict[str, str]],
    *,
    max_tokens: int,
    json_mode: bool = False,
    timeout: float = 90.0,
) -> dict[str, Any]:
    base_url = str(settings.get("baseUrl") or "").strip().rstrip("/")
    model = str(settings.get("model") or "").strip()
    api_key = str(settings.get("apiKey") or "").strip()
    if not base_url or not model or not api_key:
        raise AIError("请先在设置中填写 AI API Base URL、模型和 API Key")
    parsed = urllib.parse.urlparse(base_url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise AIError("AI API Base URL 无效")
    endpoint = base_url if base_url.endswith("/chat/completions") else base_url + "/chat/completions"
    headers = {
        "Authorization": "Bearer " + api_key,
        "Content-Type": "application/json",
        "Accept": "application/json",
        "User-Agent": "Zhigeng/1.0",
    }
    payload: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "temperature": 0.2,
        "max_tokens": max_tokens,
        "stream": False,
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(endpoint, data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read(4 * 1024 * 1024)
    except urllib.error.HTTPError as exc:
        raw = exc.read(65536) if hasattr(exc, "read") else b""
        detail = raw.decode("utf-8", "replace")
        if json_mode and exc.code in (400, 422):
            # Some OpenAI-compatible providers don't implement response_format.
            return _chat_completion(
                settings, messages, max_tokens=max_tokens, json_mode=False, timeout=timeout
            )
        raise AIError(f"AI API 返回 HTTP {exc.code}：{_field(detail, 700)}") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        reason = getattr(exc, "reason", exc)
        raise AIError(f"连接 AI API 失败：{reason}") from exc
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise AIError("AI API 返回的不是合法 JSON") from exc


def _content_from_response(response: Any) -> str:
    if not isinstance(response, dict):
        raise AIError("AI API 返回结构异常")
    choices = response.get("choices")
    if not isinstance(choices, list) or not choices:
        message = response.get("error")
        if message:
            raise AIError(f"AI API 报错：{_field(message, 700)}")
        raise AIError("AI API 没有返回 choices")
    message = choices[0].get("message") if isinstance(choices[0], dict) else None
    content = message.get("content") if isinstance(message, dict) else None
    if isinstance(content, list):
        content = "".join(
            str(part.get("text", "")) if isinstance(part, dict) else str(part) for part in content
        )
    if not isinstance(content, str) or not content.strip():
        raise AIError("AI API 返回了空内容")
    return content


def _extract_json_object(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if lines:
            lines = lines[1:]
        if lines and lines[-1].strip().startswith("```"):
            lines = lines[:-1]
        cleaned = "\n".join(lines).strip()
    try:
        value = json.loads(cleaned)
        if isinstance(value, dict):
            return value
    except json.JSONDecodeError:
        pass
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start >= 0 and end > start:
        try:
            value = json.loads(cleaned[start : end + 1])
            if isinstance(value, dict):
                return value
        except json.JSONDecodeError:
            pass
    raise AIError("AI 返回的内容不是合法 JSON 对象，请重试或换一个模型")


def generate_package(
    settings: dict[str, Any],
    prompt: str,
    schedule: str,
    *,
    timezone: str,
    existing_ids: list[str],
) -> dict[str, Any]:
    system_prompt = (
        SYSTEM_PROMPT.replace("$timezone", timezone)
        .replace("$schedule", schedule)
        .replace("$existing_ids", ", ".join(existing_ids) if existing_ids else "（暂无）")
    )
    if os.environ.get("ZHIGENG_ANDROID") == "1":
        system_prompt += (
            "\n【Android 运行环境】当前运行在 Android 版，只支持 python 运行时；"
            "禁止使用 node，即使满足用户需求也只能生成 Python 脚本。"
        )
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": prompt},
    ]
    response = _chat_completion(settings, messages, max_tokens=7000, json_mode=True)
    content = _content_from_response(response)
    result = _extract_json_object(content)
    raw_files = result.get("files")
    if not isinstance(raw_files, dict):
        raise AIError("AI 返回的 JSON 缺少 files 对象")
    try:
        files = files_from_mapping(raw_files)
        if "notify.json" not in files:
            raise PackageError("AI 生成的包缺少 notify.json")
        try:
            manifest_raw = json.loads(files["notify.json"].decode("utf-8-sig"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise PackageError(f"AI 生成的 notify.json 不合法：{exc}") from exc
        if not isinstance(manifest_raw, dict):
            raise PackageError("AI 生成的 notify.json 不是对象")
        # UI 选择的定时是权威值，避免模型自由发挥。
        manifest_raw["schedule"] = schedule
        manifest = validate_manifest(manifest_raw)
        files["notify.json"] = json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8")
        read_manifest(files)
    except PackageError as exc:
        raise AIError(f"AI 生成的脚本包未通过校验：{exc}") from exc
    if os.environ.get("ZHIGENG_ANDROID") == "1" and manifest["runtime"] != "python":
        raise AIError("Android 版只支持 Python 监控脚本，不支持 Node.js，请重新生成。")
    summary = str(result.get("summary") or "").strip()[:300] or manifest.get("description", "")
    return {
        "summary": summary,
        "files": {name: content.decode("utf-8") for name, content in files.items()},
        "manifest": manifest,
    }


def test_connection(settings: dict[str, Any]) -> str:
    response = _chat_completion(
        settings,
        [{"role": "user", "content": "请只回复：连接成功"}],
        max_tokens=16,
        json_mode=False,
        timeout=40.0,
    )
    return _content_from_response(response)[:120]
