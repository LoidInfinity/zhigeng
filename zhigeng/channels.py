from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from .util import truncate


class ChannelError(ValueError):
    pass


CHANNEL_TYPES: list[dict[str, Any]] = [
    {
        "type": "ntfy",
        "label": "ntfy",
        "description": "开源推送服务。手机安装 ntfy App，订阅一个 topic 即可收到通知。",
        "fields": [
            {
                "key": "serverUrl",
                "label": "服务地址",
                "type": "url",
                "required": False,
                "default": "https://ntfy.sh",
                "placeholder": "https://ntfy.sh",
                "help": "可以使用公共 ntfy.sh，也可以填自建服务地址。",
            },
            {
                "key": "topic",
                "label": "Topic",
                "type": "text",
                "required": True,
                "placeholder": "例如 zhigeng-8f3k2x",
                "help": "在 ntfy App 里订阅同名 topic。公共服务器上请使用难以猜测的名字。",
            },
            {
                "key": "token",
                "label": "访问令牌（可选）",
                "type": "password",
                "required": False,
                "help": "如果 topic 开启了鉴权，填写对应的 Bearer Token。",
            },
        ],
    },
    {
        "type": "bark",
        "label": "Bark",
        "description": "iOS 专用推送，复制 Bark App 里的设备密钥即可。",
        "fields": [
            {
                "key": "serverUrl",
                "label": "服务地址",
                "type": "url",
                "required": False,
                "default": "https://api.day.app",
                "placeholder": "https://api.day.app",
                "help": "也可以填自建 Bark 服务地址。",
            },
            {
                "key": "key",
                "label": "设备密钥",
                "type": "text",
                "required": True,
                "placeholder": "Bark App 首页显示的密钥",
                "help": "在 Bark App 中复制推送地址末尾的那段 key。",
            },
            {
                "key": "sound",
                "label": "提示音（可选）",
                "type": "text",
                "required": False,
                "placeholder": "例如 minuet",
            },
        ],
    },
    {
        "type": "telegram",
        "label": "Telegram",
        "description": "通过 Telegram Bot 推送到私聊或群聊。",
        "fields": [
            {
                "key": "botToken",
                "label": "Bot Token",
                "type": "password",
                "required": True,
                "placeholder": "123456789:AA...",
                "help": "在 Telegram 里找 @BotFather 创建机器人后获得。",
            },
            {
                "key": "chatId",
                "label": "Chat ID",
                "type": "text",
                "required": True,
                "placeholder": "例如 123456789",
                "help": "先给机器人发一条消息，再用 @userinfobot 获取你的 chat id。",
            },
        ],
    },
    {
        "type": "wecom",
        "label": "企业微信群机器人",
        "description": "推送到企业微信群里，适合国内网络环境。",
        "fields": [
            {
                "key": "webhook",
                "label": "Webhook 地址",
                "type": "url",
                "required": True,
                "placeholder": "https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=...",
                "help": "企业微信群 -> 群机器人 -> 添加机器人后复制 Webhook。",
            }
        ],
    },
    {
        "type": "feishu",
        "label": "飞书群机器人",
        "description": "推送到飞书群，支持自定义机器人 Webhook。",
        "fields": [
            {
                "key": "webhook",
                "label": "Webhook 地址",
                "type": "url",
                "required": True,
                "placeholder": "https://open.feishu.cn/open-apis/bot/v2/hook/...",
                "help": "飞书群 -> 设置 -> 群机器人 -> 添加自定义机器人。",
            }
        ],
    },
    {
        "type": "dingtalk",
        "label": "钉钉群机器人",
        "description": "推送到钉钉群，可选填写加签密钥。",
        "fields": [
            {
                "key": "webhook",
                "label": "Webhook 地址",
                "type": "url",
                "required": True,
                "placeholder": "https://oapi.dingtalk.com/robot/send?access_token=...",
                "help": "钉钉群 -> 群设置 -> 机器人 -> 添加自定义机器人。",
            },
            {
                "key": "secret",
                "label": "加签密钥（可选）",
                "type": "password",
                "required": False,
                "placeholder": "SEC...",
                "help": "安全设置选择“加签”时填写。",
            },
        ],
    },
    {
        "type": "webhook",
        "label": "通用 Webhook",
        "description": "把完整通知以 JSON POST 到你自己的服务，适合二次集成。",
        "fields": [
            {
                "key": "url",
                "label": "Webhook 地址",
                "type": "url",
                "required": True,
                "placeholder": "https://example.com/hooks/zhigeng",
                "help": "会以 application/json 发送 POST 请求。",
            },
            {
                "key": "headers",
                "label": "附加请求头（可选）",
                "type": "json",
                "required": False,
                "placeholder": "{\"X-Secret\": \"...\"}",
                "help": "JSON 对象，可用于鉴权。",
            },
        ],
    },
]

CHANNEL_TYPE_MAP = {item["type"]: item for item in CHANNEL_TYPES}


def _field_map(channel_type: str) -> dict[str, dict[str, Any]]:
    meta = CHANNEL_TYPE_MAP.get(channel_type)
    if not meta:
        raise ChannelError(f"不支持的推送渠道类型：{channel_type}")
    return {field["key"]: field for field in meta["fields"]}


def _check_url(value: str, label: str) -> str:
    text = value.strip()
    parsed = urllib.parse.urlparse(text)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ChannelError(f"{label} 必须是完整的 http(s) 地址")
    if any(ch.isspace() for ch in text):
        raise ChannelError(f"{label} 不能包含空白字符")
    return text


def validate_channel_config(channel_type: str, config: Any) -> dict[str, Any]:
    if not isinstance(config, dict):
        raise ChannelError("渠道配置必须是 JSON 对象")
    fields = _field_map(channel_type)
    normalized: dict[str, Any] = {}
    for key, field in fields.items():
        value = config.get(key, field.get("default", ""))
        if value is None:
            value = ""
        if field["type"] == "json":
            if isinstance(value, str):
                value = value.strip()
                if not value:
                    normalized[key] = {}
                    continue
                try:
                    value = json.loads(value)
                except json.JSONDecodeError as exc:
                    raise ChannelError(f"{field['label']} 必须是合法 JSON：{exc.msg}") from exc
            if not isinstance(value, dict):
                raise ChannelError(f"{field['label']} 必须是 JSON 对象")
            clean: dict[str, str] = {}
            for header_key, header_value in value.items():
                if not isinstance(header_key, str) or not header_key.strip():
                    raise ChannelError("请求头名称必须是非空字符串")
                if any(ch in header_key for ch in "\r\n:"):
                    raise ChannelError("请求头名称非法")
                if not isinstance(header_value, str):
                    raise ChannelError("请求头的值必须是字符串")
                if "\r" in header_value or "\n" in header_value:
                    raise ChannelError("请求头的值不能包含换行")
                clean[header_key.strip()] = header_value
            normalized[key] = clean
            continue
        text = str(value).strip()
        if field.get("required") and not text:
            raise ChannelError(f"{field['label']} 不能为空")
        if field["type"] == "url" and text:
            text = _check_url(text, field["label"])
            if key in ("serverUrl",) or channel_type in ("ntfy", "bark") and key == "serverUrl":
                text = text.rstrip("/")
        if channel_type == "ntfy" and key == "serverUrl" and not text:
            text = "https://ntfy.sh"
        if channel_type == "bark" and key == "serverUrl" and not text:
            text = "https://api.day.app"
        normalized[key] = text
    return normalized


class _HttpResult:
    def __init__(self, status: int, body: str):
        self.status = status
        self.body = body

    @property
    def ok(self) -> bool:
        return 200 <= self.status < 300

    def json(self) -> Any:
        try:
            return json.loads(self.body)
        except (ValueError, TypeError):
            return None


def _http_json(
    method: str,
    url: str,
    payload: Any | None,
    headers: dict[str, str] | None = None,
    timeout: float = 10.0,
) -> _HttpResult:
    request_headers = {
        "User-Agent": "Zhigeng/1.0 (+notification-aggregator)",
        "Accept": "application/json",
    }
    if payload is not None:
        request_headers["Content-Type"] = "application/json; charset=utf-8"
    if headers:
        request_headers.update(headers)
    data = None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(url, data=data, headers=request_headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read(65536)
            return _HttpResult(response.status, raw.decode("utf-8", "replace"))
    except urllib.error.HTTPError as exc:
        raw = exc.read(65536) if hasattr(exc, "read") else b""
        return _HttpResult(exc.code, raw.decode("utf-8", "replace"))
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        reason = getattr(exc, "reason", exc)
        raise ChannelError(f"网络请求失败：{reason}") from exc


def _api_error(response: _HttpResult, label: str) -> str | None:
    if not response.ok:
        return f"HTTP {response.status}：{truncate(response.body, 260)}"
    parsed = response.json()
    if isinstance(parsed, dict):
        code = parsed.get("code", parsed.get("errcode", parsed.get("StatusCode")))
        # Bark 用 code=200 表示成功，企业微信/飞书/钉钉用 0 表示成功。
        if code is not None and code not in (0, 200) and not parsed.get("ok"):
            message = parsed.get("msg") or parsed.get("errmsg") or parsed.get("message") or response.body
            return f"{label} 返回错误：{truncate(str(message), 260)}"
    return None


def _message_text(notification: dict[str, Any]) -> str:
    parts = [str(notification.get("title") or "")]
    if notification.get("body"):
        parts.append(str(notification["body"]))
    if notification.get("url"):
        parts.append(str(notification["url"]))
    return "\n".join(part for part in parts if part)


def send_channel(channel: dict[str, Any], notification: dict[str, Any], test: bool = False) -> dict[str, Any]:
    """Deliver one notification to one channel and return a delivery record."""
    channel_type = channel["type"]
    config = channel.get("config") or {}
    result: dict[str, Any] = {
        "channelId": channel.get("id"),
        "name": channel.get("name"),
        "type": channel_type,
        "ok": False,
        "error": None,
    }
    try:
        fields = _field_map(channel_type)
        title = str(notification.get("title") or "知更通知")
        body = str(notification.get("body") or "")
        url = str(notification.get("url") or "")
        priority = str(notification.get("priority") or "normal")
        if channel_type == "ntfy":
            server = str(config.get("serverUrl") or "https://ntfy.sh").rstrip("/")
            payload: dict[str, Any] = {
                "topic": config.get("topic", ""),
                "title": title,
                "message": body or title,
                "priority": {"low": 2, "normal": 3, "high": 4, "urgent": 5}.get(priority, 3),
                "tags": ["bell"] + [str(tag) for tag in (notification.get("tags") or [])][:5],
            }
            if url:
                payload["click"] = url
            headers = {}
            if config.get("token"):
                headers["Authorization"] = "Bearer " + str(config["token"])
            response = _http_json("POST", server + "/", payload, headers=headers)
            error = None if response.ok else f"HTTP {response.status}：{truncate(response.body, 260)}"
        elif channel_type == "bark":
            server = str(config.get("serverUrl") or "https://api.day.app").rstrip("/")
            payload = {
                "title": title,
                "body": body or title,
                "group": "知更",
            }
            if url:
                payload["url"] = url
            if config.get("sound"):
                payload["sound"] = config["sound"]
            response = _http_json("POST", f"{server}/{urllib.parse.quote(str(config.get('key', '')))}", payload)
            error = _api_error(response, "Bark")
        elif channel_type == "telegram":
            token = urllib.parse.quote(str(config.get("botToken", "")), safe=":")
            payload = {
                "chat_id": config.get("chatId"),
                "text": _message_text(notification),
                "disable_web_page_preview": True,
            }
            response = _http_json("POST", f"https://api.telegram.org/bot{token}/sendMessage", payload)
            if response.ok:
                parsed = response.json()
                error = None if isinstance(parsed, dict) and parsed.get("ok") else "Telegram API 未确认发送成功"
            else:
                error = f"Telegram HTTP {response.status}：{truncate(response.body, 260)}"
        elif channel_type == "wecom":
            content_parts = [f"### {title}"]
            if body:
                content_parts.append(body)
            if url:
                content_parts.append(f"[查看详情]({url})")
            payload = {"msgtype": "markdown", "markdown": {"content": "\n".join(content_parts)[:4000]}}
            response = _http_json("POST", config["webhook"], payload)
            error = _api_error(response, "企业微信")
        elif channel_type == "feishu":
            payload = {
                "msg_type": "text",
                "content": {"text": "【知更】\n" + _message_text(notification)},
            }
            response = _http_json("POST", config["webhook"], payload)
            error = _api_error(response, "飞书")
        elif channel_type == "dingtalk":
            webhook = str(config["webhook"])
            if config.get("secret"):
                timestamp = str(int(time.time() * 1000))
                string_to_sign = f"{timestamp}\n{config['secret']}"
                digest = hmac.new(
                    str(config["secret"]).encode("utf-8"),
                    string_to_sign.encode("utf-8"),
                    hashlib.sha256,
                ).digest()
                sign = urllib.parse.quote_plus(base64.b64encode(digest))
                webhook += ("&" if "?" in webhook else "?") + f"timestamp={timestamp}&sign={sign}"
            text_parts = [f"### {title}"]
            if body:
                text_parts.append(body)
            if url:
                text_parts.append(f"[查看详情]({url})")
            payload = {"msgtype": "markdown", "markdown": {"title": title, "text": "\n\n".join(text_parts)[:4000]}}
            response = _http_json("POST", webhook, payload)
            error = _api_error(response, "钉钉")
        elif channel_type == "webhook":
            payload = {
                "app": "zhigeng",
                "event": "test" if test else "notification",
                "test": bool(test),
                "notification": {
                    "id": notification.get("id"),
                    "sourceId": notification.get("sourceId"),
                    "sourceName": notification.get("sourceName"),
                    "title": title,
                    "body": body,
                    "url": url,
                    "priority": priority,
                    "tags": notification.get("tags") or [],
                    "createdAt": notification.get("createdAt"),
                },
            }
            response = _http_json("POST", config["url"], payload, headers=config.get("headers") or {})
            error = None if response.ok else f"Webhook HTTP {response.status}：{truncate(response.body, 260)}"
        else:
            raise ChannelError(f"不支持的渠道类型：{channel_type}")
        if error:
            result["error"] = error
        else:
            result["ok"] = True
    except ChannelError as exc:
        result["error"] = str(exc)
    except Exception as exc:  # keep one broken channel from breaking a check
        result["error"] = f"推送异常：{type(exc).__name__}: {truncate(str(exc), 200)}"
    return result


def test_notification() -> dict[str, Any]:
    return {
        "id": "test-notification",
        "sourceId": None,
        "sourceName": "知更",
        "title": "知更渠道测试",
        "body": "如果你看到这条消息，说明这个推送渠道已经配置成功。",
        "url": "",
        "priority": "normal",
        "tags": ["test"],
        "createdAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
