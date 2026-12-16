import json
import os
import sys
import urllib.request
from datetime import datetime, timezone

HOME_URL = "https://codex-reset.com/"
TIMELINE_URL = "https://codex-reset.com/timeline"
USER_AGENT = "ZhigengMonitor/1.0 (personal self-hosted notification script)"
REQUEST_TIMEOUT = 12


def load_context():
    try:
        return json.loads(os.environ.get("SIGNAL_CONTEXT", "{}"))
    except json.JSONDecodeError:
        return {}


def parse_time(value):
    if not value:
        return None
    text = str(value).strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def fetch_feed(url):
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/json",
            "Cache-Control": "no-cache",
        },
    )
    with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT) as response:
        payload = json.loads(response.read().decode("utf-8"))
    if not isinstance(payload, dict) or not isinstance(payload.get("events"), list):
        raise RuntimeError("返回内容缺少 events 数组")
    return payload


def event_id(event):
    value = event.get("id") or event.get("url")
    if not value:
        value = "{}|{}".format(event.get("announced_at") or "", event.get("summary") or "")
    return str(value)


def event_text(event):
    if event.get("type") == "credits":
        text = event.get("localized_text") or event.get("text")
    else:
        text = event.get("localized_summary") or event.get("summary")
    text = str(text or event.get("summary") or "").strip()
    return text[:700]


def in_scope(event, include_banked):
    if not isinstance(event, dict):
        return False
    group = str(event.get("group") or event.get("type") or "")
    wanted = {"reset"}
    if include_banked:
        wanted.add("credits")
    if group not in wanted:
        return False
    scope = event.get("scope")
    return scope in (None, "", "global")


def main():
    ctx = load_context()
    config = ctx.get("config") or {}
    state = ctx.get("state") or {}
    include_banked = bool(config.get("include_banked", False))
    feed_url = str(
        config.get("feed_url")
        or "https://codex-reset.com/api/feed?locale=zh"
    ).strip()
    if "fallback_feed_url" in config:
        fallback_url = str(config.get("fallback_feed_url") or "").strip()
    else:
        fallback_url = "https://codex-reset.com/api/feed"
    urls = []
    for url in (feed_url, fallback_url):
        if url and url not in urls:
            urls.append(url)

    feed = None
    source_url = feed_url
    errors = []
    for url in urls:
        try:
            feed = fetch_feed(url)
            source_url = url
            break
        except Exception as exc:
            errors.append("{}: {}".format(url, exc))
    if feed is None:
        print("获取 Codex 重置追踪数据失败：" + "；".join(errors), file=sys.stderr)
        return 1

    timezone_info = timezone.utc
    now = parse_time(ctx.get("now"))
    if now is not None and now.tzinfo is not None:
        timezone_info = now.tzinfo

    scoped = [
        event
        for event in feed.get("events") or []
        if in_scope(event, include_banked) and parse_time(event.get("announced_at"))
    ]
    scoped.sort(
        key=lambda event: (parse_time(event.get("announced_at")), event_id(event)),
        reverse=True,
    )

    first_run = not state.get("initialized")
    mode_changed = (not first_run) and bool(state.get("includeBanked")) != include_banked
    baseline = first_run or mode_changed
    known_ids = set(str(item) for item in (state.get("knownEventIds") or []))
    known_since = str(state.get("knownSince") or "")
    known_since_time = parse_time(known_since)

    def is_new(event):
        if baseline:
            return False
        if event_id(event) in known_ids:
            return False
        announced = parse_time(event.get("announced_at"))
        if known_since_time is not None and announced is not None and announced <= known_since_time:
            return False
        return True

    all_new_events = [event for event in scoped if is_new(event)]
    new_events = all_new_events[:5]

    def source_link(event):
        url = str(event.get("url") or "").strip()
        if url.startswith("http://") or url.startswith("https://"):
            return url
        return TIMELINE_URL

    def format_when(value):
        parsed = parse_time(value)
        if parsed is None:
            return "—"
        return parsed.astimezone(timezone_info).strftime("%Y-%m-%d %H:%M")

    notifications = []
    stale = bool(feed.get("stale"))

    if first_run:
        latest = scoped[0] if scoped else None
        lines = ["会追踪 Tibo 公开的 Codex / ChatGPT Work 额度重置消息，预告和确认都会通知。"]
        if latest is not None:
            lines.append("最近一条重置消息（{}）：{}".format(
                format_when(latest.get("announced_at")), event_text(latest)
            ))
        lines.append("当前没有更早的消息会补发；之后只推送新消息。")
        lines.append("数据：codex-reset.com（第三方追踪，非 OpenAI 官方）。")
        if stale:
            lines.append("注意：数据源当前标记为延迟。")
        notifications.append(
            {
                "title": "Codex 重置追踪已启用",
                "body": "\n\n".join(lines)[:1200],
                "url": source_link(latest) if latest is not None else HOME_URL,
                "priority": "normal",
                "tags": ["codex", "reset"],
                "dedupeKey": "codex-reset:init",
            }
        )
    else:
        for event in new_events:
            is_banked = str(event.get("group") or event.get("type")) == "credits"
            if is_banked:
                title = "Codex 重置卡有新消息"
                priority = "normal"
                tags = ["codex", "banked"]
            else:
                title = "Codex 额度重置有新消息"
                priority = "high"
                tags = ["codex", "reset"]
            lines = [event_text(event)]
            window = event.get("official_window")
            if isinstance(window, dict) and window.get("label"):
                lines.append("预告时间：{}".format(window.get("label")))
            lines.append("公告时间：{}（服务器时间）".format(format_when(event.get("announced_at"))))
            lines.append("来源：codex-reset.com 追踪的 Tibo 公开公告（第三方，非 OpenAI 官方）。")
            notifications.append(
                {
                    "title": title,
                    "body": "\n\n".join(lines)[:1600],
                    "url": source_link(event),
                    "priority": priority,
                    "tags": tags,
                    "dedupeKey": "codex-reset:event:{}".format(event_id(event)),
                }
            )

    kept = scoped[:200]
    kept_ids = sorted({event_id(event) for event in kept})
    kept_since = min((str(event.get("announced_at") or "") for event in kept), default="")
    new_state = {
        "initialized": True,
        "includeBanked": include_banked,
        "knownEventIds": kept_ids,
        "knownSince": kept_since,
        "lastCheckedAt": ctx.get("now"),
        "lastFeedFetchedAt": feed.get("fetched_at"),
        "source": source_url,
    }

    latest = scoped[0] if scoped else None
    if first_run:
        summary = "Codex 重置追踪已启用；已记录 {} 条相关消息。".format(len(scoped))
    elif mode_changed:
        summary = "监控配置已变更，已重新记录当前消息基线。"
    elif all_new_events:
        summary = "发现 {} 条新的 Codex 重置相关消息，推送了最近 {} 条。".format(
            len(all_new_events), len(new_events)
        )
    else:
        summary = "没有新的 Codex 重置消息"
        if latest is not None:
            summary += "；最近一条：{}".format(format_when(latest.get("announced_at")))
        summary += "。"
    if stale:
        summary += " 数据源当前标记为延迟。"

    print(
        json.dumps(
            {
                "notifications": notifications,
                "state": new_state,
                "summary": summary,
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
