import json
import os
import sys
import urllib.request

PROVIDER = "GitHub"
API_URL = "https://www.githubstatus.com/api/v2/summary.json"
PAGE_URL = "https://www.githubstatus.com/"
USER_AGENT = "ZhigengMonitor/1.0 (github-status)"

INDICATOR_LABELS = {
    "none": "全部系统正常",
    "minor": "部分服务异常",
    "major": "大范围故障",
    "critical": "严重故障",
    "maintenance": "计划维护中",
}
COMPONENT_LABELS = {
    "operational": "正常",
    "degraded_performance": "性能下降",
    "partial_outage": "部分中断",
    "major_outage": "严重中断",
    "under_maintenance": "维护中",
}
CLOSED_INCIDENT_STATUSES = {"resolved", "postmortem", "completed"}


def load_context():
    try:
        return json.loads(os.environ.get("SIGNAL_CONTEXT", "{}"))
    except json.JSONDecodeError:
        return {}


def fetch_summary():
    request = urllib.request.Request(
        API_URL,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/json",
        },
    )
    with urllib.request.urlopen(request, timeout=15) as response:
        return json.loads(response.read().decode("utf-8"))


def component_map(payload):
    result = {}
    for component in payload.get("components") or []:
        if component.get("group"):
            continue
        name = str(component.get("name") or "").strip()
        if not name or name.lower().startswith("visit "):
            continue
        component_id = str(component.get("id") or name)
        result[component_id] = {
            "name": name,
            "status": str(component.get("status") or "unknown"),
        }
    return result


def degraded_names(components):
    names = []
    for item in components.values():
        if item["status"] != "operational" and item["name"] not in names:
            names.append(item["name"])
    return names


def component_summary(components):
    names = degraded_names(components)
    if not names:
        return "所有组件运行正常。"
    shown = "、".join(names[:6])
    suffix = " 等" if len(names) > 6 else ""
    return f"异常组件：{shown}{suffix}。"


def latest_update(incident):
    updates = incident.get("incident_updates") or []
    if not updates:
        return ""
    body = str(updates[0].get("body") or "").strip()
    return body[:260]


def main():
    ctx = load_context()
    state = ctx.get("state") or {}
    try:
        payload = fetch_summary()
    except Exception as exc:
        print(f"获取 {PROVIDER} 状态失败: {exc}", file=sys.stderr)
        return 1
    status = payload.get("status") or {}
    indicator = str(status.get("indicator") or "unknown")
    description = str(status.get("description") or "Unknown").strip()
    label = INDICATOR_LABELS.get(indicator, description)

    components = component_map(payload)
    all_incidents = payload.get("incidents") or []
    active_incidents = [
        incident
        for incident in all_incidents
        if str(incident.get("status") or "").lower() not in CLOSED_INCIDENT_STATUSES
    ]
    active_ids = [str(incident.get("id")) for incident in active_incidents if incident.get("id")]
    notifications = []

    if not state.get("initialized"):
        if indicator == "none":
            title = f"{PROVIDER} 全部系统正常"
            body = f"当前 {len(components)} 个组件运行正常，没有进行中的事件。"
        else:
            title = f"{PROVIDER} 状态：{label}"
            body = f"状态页说明：{description}。{component_summary(components)}"
            if active_incidents:
                body += " 进行中的事件：" + "；".join(
                    str(item.get("name") or "未命名事件") for item in active_incidents[:3]
                )
        notifications.append(
            {
                "title": title,
                "body": body[:1000],
                "url": PAGE_URL,
                "priority": priority_for(indicator),
                "tags": ["github", "status"],
                "dedupeKey": f"github:initial:{indicator}",
            }
        )
    else:
        previous_ids = set(str(item) for item in state.get("activeIncidentIds") or [])
        new_incidents = [
            incident
            for incident in active_incidents
            if str(incident.get("id")) not in previous_ids
        ]
        previous_indicator = state.get("indicator")
        previous_components = state.get("componentStatuses") or {}
        changed_ids = [
            component_id
            for component_id, item in components.items()
            if component_id in previous_components
            and previous_components[component_id] != item["status"]
        ]
        status_changed = previous_indicator != indicator

        for incident in new_incidents[:5]:
            name = str(incident.get("name") or "未命名事件")
            impact = str(incident.get("impact") or "unknown")
            incident_status = str(incident.get("status") or "unknown")
            body = f"影响级别：{impact}，当前状态：{incident_status}。"
            update = latest_update(incident)
            if update:
                body += f" 最新进展：{update}"
            notifications.append(
                {
                    "title": f"{PROVIDER} 新事件：{name}",
                    "body": body[:1000],
                    "url": str(incident.get("shortlink") or PAGE_URL),
                    "priority": "urgent" if impact in ("critical", "major") else "high",
                    "tags": ["github", "incident"],
                    "dedupeKey": f"github:incident:{incident.get('id')}",
                }
            )

        if not new_incidents and (status_changed or changed_ids):
            if indicator == "none":
                title = f"{PROVIDER} 已恢复正常"
                body = "状态页显示所有系统正常，之前的异常已经解除。"
                priority = "normal"
            else:
                title = f"{PROVIDER} 状态变化：{label}"
                body = f"状态页说明：{description}。{component_summary(components)}"
                priority = priority_for(indicator)
            if changed_ids:
                changed_names = [
                    f"{components[item]['name']}（{COMPONENT_LABELS.get(components[item]['status'], components[item]['status'])}）"
                    for item in changed_ids[:6]
                    if item in components
                ]
                if changed_names:
                    body += " 组件变化：" + "、".join(changed_names) + "。"
            notifications.append(
                {
                    "title": title,
                    "body": body[:1000],
                    "url": PAGE_URL,
                    "priority": priority,
                    "tags": ["github", "status"],
                    "dedupeKey": f"github:status:{indicator}",
                }
            )

    state = {
        "initialized": True,
        "indicator": indicator,
        "description": description,
        "activeIncidentIds": active_ids,
        "componentStatuses": {
            component_id: item["status"] for component_id, item in components.items()
        },
        "checkedAt": ctx.get("now"),
    }
    summary = (
        f"{PROVIDER}：{description}，{len(active_incidents)} 个进行中的事件，"
        f"{len(degraded_names(components))} 个异常组件。"
    )
    print(
        json.dumps(
            {"notifications": notifications, "state": state, "summary": summary},
            ensure_ascii=False,
        )
    )
    return 0


def priority_for(indicator):
    if indicator in ("major", "critical"):
        return "urgent"
    if indicator in ("minor", "maintenance"):
        return "high"
    return "normal"


if __name__ == "__main__":
    sys.exit(main())
