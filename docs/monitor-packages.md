# 监控脚本包格式

知更中的每个监控都由一个脚本包描述。内置模板和 AI 生成的监控都使用同一套格式，也可以手工编写后导入。

## 包结构

```text
my-monitor.zip
├─ notify.json      清单（必须在根目录）
└─ check.py         入口脚本（或 check.js / check.mjs / check.cjs）
```

包内可以包含辅助模块或资源文件。约束如下：

- 最多 80 个文件；
- 单个文件最大 512 KB；
- 解压后总大小最大 8 MB；
- ZIP 文件本身最大 5 MB；
- 禁止绝对路径、`..` 路径、符号链接和加密条目。

## `notify.json`

```json
{
  "id": "my-monitor",
  "name": "我的监控",
  "version": "1.0.0",
  "description": "一句话说明",
  "runtime": "python",
  "entry": "check.py",
  "schedule": "*/30 * * * *",
  "timeoutSec": 30,
  "config": { "symbol": "600519" },
  "secrets": ["MY_TOKEN"],
  "dedupeWindowMin": 720
}
```

| 字段 | 说明 |
| --- | --- |
| `id` | 2–49 位小写字母、数字或连字符，且以字母或数字开头；作为主键和包目录名 |
| `name` / `description` / `version` | 展示信息 |
| `runtime` | `python` 或 `node`；Android 版只支持 `python` |
| `entry` | Python 必须是 `.py`；Node 必须是 `.js` / `.mjs` / `.cjs` |
| `schedule` | 五段 cron：分 时 日 月 周，例如 `*/15 * * * *`、`10 15 * * 1-5` |
| `timeoutSec` | 1–300 秒，默认 30 |
| `config` | 配置默认值；安装后可在界面中修改 |
| `secrets` | 需要用户填写的密钥名列表；只作为提示，实际值在界面里填写 |
| `dedupeWindowMin` | 相同 `dedupeKey` 的重复抑制窗口，单位为分钟；0–43200，默认 720 |

## 运行器传给脚本的输入

运行时通过环境变量 `SIGNAL_CONTEXT` 传入一个 JSON 对象：

```json
{
  "source": { "id": "my-monitor", "name": "我的监控" },
  "config": { "symbol": "600519" },
  "secrets": { "MY_TOKEN": "..." },
  "state": {},
  "now": "2026-12-15T17:00:00+08:00",
  "lastRunAt": null
}
```

- `state` 是上次成功运行保存的内容，首次为 `{}`。
- `now` 按服务设置的时区给出，格式为带时区的 ISO 8601 时间。
- 上下文最大 24 KB；`state` 最大 16 KB。不要在这里保存大量历史数据。
- 桌面/服务器版本中，脚本不会继承服务端环境变量；它只能通过上下文拿到自己的配置、密钥和状态。Android 版在应用进程内执行，仍可读取应用进程环境变量，请只依赖上下文和明确的包内文件。

## Android 运行时差异

Android 应用只支持 `runtime: "python"`。脚本在应用进程内串行执行，不会启动独立解释器；Node 脚本无法安装或运行。超时通过线程中断尽力实现，阻塞在原生调用中的脚本可能无法及时终止。需要同时兼容桌面和 Android 的脚本，请只使用 Python 标准库和 `SIGNAL_CONTEXT` 上下文，不要依赖进程环境、后台线程或包目录之外的可写路径。

## 脚本的输出

成功时，stdout 只能输出一个 JSON 对象；调试信息请写到 stderr：

```json
{
  "notifications": [
    {
      "title": "标题",
      "body": "正文",
      "url": "https://example.com/detail",
      "priority": "normal",
      "tags": ["stock"],
      "dedupeKey": "stock:600519:2026-12-15"
    }
  ],
  "state": { "lastNotice": "2026-12-15" },
  "summary": "本次检查的一句话结果"
}
```

约束：

- `title` 必填；`body`、`url`、`tags`、`dedupeKey` 可选。
- `priority` 只能是 `low`、`normal`、`high`、`urgent`。
- 每次最多返回 10 条通知；`url` 只允许 `http(s)`。
- 不需要通知时返回 `notifications: []`，但仍可以更新 `state`。
- 退出码非 0、超时、stdout 不是合法 JSON 都会记为失败，不会推送误导性的「正常」通知。
- 应用还会根据「相同标题 + 正文 + 链接」生成默认去重键，与显式 `dedupeKey` 一起用于去重。

## 最小 Python 示例

```python
import json
import os

ctx = json.loads(os.environ.get("SIGNAL_CONTEXT", "{}"))
state = ctx.get("state") or {}

print(json.dumps({
    "notifications": [
        {"title": "示例通知", "body": "只在需要时出现", "priority": "normal"}
    ],
    "state": {"runs": int(state.get("runs", 0)) + 1},
    "summary": "检查完成",
}, ensure_ascii=False))
```

## 编写建议

- 只使用 Python 标准库或 Node.js 内置模块，避免依赖用户的本地环境；需要兼容 Android 时请使用 Python 标准库。
- 所有网络请求都设置超时和明确的 User-Agent；抓取失败时向 stderr 输出清晰错误并返回非零状态。
- 变化型监控把已通知事件保存到 `state`；定期报告可以在 `dedupeKey` 中加入日期或小时，避免重复推送。
- 不要把凭据写死。需要密钥时在 `secrets` 中声明，并从 `ctx["secrets"]` 读取。
- 不要读取包目录以外的本地文件，也不要执行不受信任的外部命令。
- 脚本不是沙箱，它以运行知更的操作系统用户权限执行；请只分发和导入可信代码。

## 相关文档

- [通知渠道与 Webhook](channels.md)
- [Android 应用](android.md)
- [开发文档](development.md)
- [贡献指南](../CONTRIBUTING.md)
