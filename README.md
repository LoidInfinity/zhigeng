# 知更 · 通知聚合器

[![CI](https://github.com/LoidInfinity/zhigeng/actions/workflows/ci.yml/badge.svg)](https://github.com/LoidInfinity/zhigeng/actions/workflows/ci.yml)

> 只让重要的事，来找你。

知更是一个自托管的个人通知聚合器：你在应用里描述自己关心的事，AI 把它写成一个可导入的监控脚本包；知更按 cron 定时执行、保存状态、抑制重复通知，并把值得知道的变化送进站内收件箱和你的手机。

它不依赖任何第三方运行时库：后端只用 Python 标准库，前端只用原生 HTML / CSS / JavaScript。运行要求：**Python 3.11+**。Node.js 只在你想运行 Node 监控脚本时才需要。

项目名：**知更（Zhigeng）**。程序仓库为 [`zhigeng`](https://github.com/LoidInfinity/zhigeng)，等社区插件生态成熟后再拆出 `zhigeng-plugins` 资源仓库（当前仍建议单仓库）。

## 目录

- [为什么又写了一个](#为什么又写了一个)
- [功能](#功能)
- [界面预览](#界面预览)
- [快速开始](#快速开始)
- [Windows 便携版](#windows-便携版)
- [内置模板](#内置模板)
- [让 AI 写监控](#让-ai-写监控)
- [脚本包协议](#脚本包协议)
- [推送渠道](#推送渠道)
- [安全与边界](#安全与边界)
- [已知限制](#已知限制)
- [常见问题与排查](#常见问题与排查)
- [测试](#测试)
- [GitHub Actions 与发布](#github-actions-与发布)
- [项目结构](#项目结构)

## 为什么又写了一个

按你的要求，我先在 GitHub 上调研了通知聚合、自定义监控和定时推送方向的现成项目。下面是截至 **2026-12-15** 用 GitHub API 搜索时比较接近的几个：

| 项目 | 它擅长什么 | 离需求的差距 |
| --- | --- | --- |
| [Huginn](https://github.com/huginn/huginn)（约 5.1 万星） | 自托管的 Agent 自动化。Agent 可以定时执行，Scenario 支持导出/导入 JSON，并能发邮件、Slack、Telegram 等通知 | 最接近的现成方案，但核心是预定义 Agent + Scenario 连接；没有“让 AI 生成一个脚本包、导入、运行”的完整流程，也没有手机端收件箱 |
| [changedetection.io](https://github.com/dgtlmoon/changedetection.io)（约 3.6 万星） | 网页变化监控、浏览器步骤、价格提醒、多种通知渠道，并支持 LLM 摘要/MCP | 专注网页变化，不是通用的“任意信息源 + AI 写检查脚本”平台 |
| [n8n](https://github.com/n8n-io/n8n)（约 21 万星） | 通用工作流自动化，有自定义代码节点、AI 能力和数百个集成 | 可以用它搭出类似系统，但它不是专门的通知聚合产品，也没有“AI 脚本包 → 一键导入 → 手机收件箱”的现成体验 |
| [daily_stock_analysis](https://github.com/ZhuLinsen/daily_stock_analysis)（约 7.7 万星） | LLM 驱动的多市场股票分析、定时运行、多推送渠道 | 只解决股票分析和播报，不能监控任意事物 |
| [vibenotifications](https://github.com/itsryanarmani/vibenotifications) | 把 GitHub、Slack、股票提醒拉到 Claude Code 终端里 | 终端 CLI，不面向手机，也没有 AI 生成并导入脚本包的流程 |

**结论：没有找到一个项目同时覆盖“AI 编写检查脚本 → 打包导入 → 定时执行 → 聚合去重 → 手机推送”。** 因此这里实现了一个聚焦这条路径的轻量应用。Huginn 和 n8n 依然是更通用的自动化工具，知更不是要替代它们。

## 功能

- **AI 生成监控**：接入任意 OpenAI 兼容的 Chat Completions API（DeepSeek、OpenAI 等）。生成后先展示清单和代码预览；你检查、修改、确认后才安装执行。
- **ZIP 脚本包导入**：根目录有 `notify.json` + 入口脚本即可。也支持直接把 AI 对话里得到的包导入。
- **定时执行**：五段 cron，按服务器时区解释；每个监控可独立启用、暂停、修改频率、手动执行。
- **状态与去重**：脚本返回的 `state` 保存到 SQLite；支持 `dedupeKey` 和应用级重复抑制窗口，避免同一事件每轮刷屏。
- **聚合收件箱**：未读/已读、优先级、来源、跳转原链接、渠道送达状态。
- **推送渠道**：ntfy、Bark、Telegram、企业微信群机器人、飞书群机器人、钉钉群机器人（支持加签）、通用 Webhook。
- **运行可靠**：脚本超时终止、退出码/JSON 校验、失败信息可查、应用重启后中断的运行会标记为失败、停机后到期任务会补跑一次。
- **移动端优先界面**：响应式 Web + PWA 资源；手机上可作为页面使用，浏览器提醒和 PWA 安装在 HTTPS / localhost 下可用。
- **安全基线**：默认只监听本机；登录令牌（Cookie 或 Bearer）；脚本 ZIP 有路径穿越/大小/文件数校验；脚本环境只传入自己的配置、密钥、状态和一个精简的运行时环境，不继承服务端环境变量。
- **内置模板**：GitHub 状态、OpenAI 状态、Codex 额度重置、A 股收盘价四个可直接用的模板，以及对应可下载 ZIP。

## 界面预览

> 截图里的 AI 提供方和 Webhook 使用本地 mock 服务，用来展示完整流程；真实使用时替换成你自己的 API 和渠道。

![收件箱](docs/screenshots/desktop-inbox.png)

![监控列表](docs/screenshots/desktop-sources.png)

![AI 生成后的脚本预览](docs/screenshots/desktop-ai-preview.png)

![推送渠道](docs/screenshots/desktop-channels.png)

<p>
  <img src="docs/screenshots/mobile-inbox.png" width="320" alt="手机收件箱" />
  <img src="docs/screenshots/mobile-sources.png" width="320" alt="手机监控列表" />
</p>

![登录页](docs/screenshots/desktop-login.png)

## 快速开始

### 1. 启动

要求 Python 3.11+。

```bash
cd D:\project\zhigeng
python -m zhigeng
```

Windows 下也可以双击 `start.bat`，它会用系统 Python 启动并自动打开浏览器。首次启动会在终端显示访问地址和随机登录令牌，例如：

```text
知更 1.1.0 - 只让重要的事来找你
打开页面: http://127.0.0.1:8765
登录令牌: xxxxxxxxxxxxxxxxxxxxxxxx
```

打开页面并输入令牌即可。令牌也会保存到 `data/access-token.txt`。想固定令牌，可以在启动前设置环境变量：

```powershell
$env:ZHIGENG_TOKEN = "请换成一个足够长的随机字符串"
python -m zhigeng
```

### 2. 从模板开始

进入「监控」→「模板库」，点击「添加并运行」。模板会自动安装并做第一次检查：

- GitHub / OpenAI 状态：首次运行发一条当前状态，之后只在出现新事件、状态变化或恢复时通知。
- Codex 额度重置：每 5 分钟检查 `codex-reset.com` 是否有 Tibo 新发布的 Codex / ChatGPT Work 全体重置消息，有就提醒。
- A 股收盘价：每个工作日 15:10 发一条收盘报告。默认是贵州茅台 `1.600519`，在监控「设置」里改 `config.secid` 即可换成其他 A 股。

### 3. 添加手机推送

进入「推送渠道」添加一个渠道。推荐从 **ntfy** 开始：

1. 手机安装 ntfy App，订阅一个自己创建、难以猜测的 topic（公共服务器上不要用 `test` 这类名字）。
2. 在知更里添加 ntfy，填入相同的 topic。
3. 点击「发送测试」，确认手机收到消息。

之后新通知默认会发送到全部已启用渠道。你也可以在单个监控的「设置」里只选特定渠道。站内收件箱始终会收到。

### 4. 配置 AI

进入「设置」→「AI 脚本引擎」，填写 OpenAI 兼容的 Base URL、模型和 API Key，然后点「测试连接」。默认值是 DeepSeek：

```text
Base URL: https://api.deepseek.com/v1
Model:    deepseek-chat
```

用 OpenAI 时改成 `https://api.openai.com/v1` 和例如 `gpt-4o-mini`。API Key 只保存在服务端数据目录的 SQLite 中，不会回传浏览器。也可以通过环境变量提供：

```powershell
$env:ZHIGENG_AI_BASE_URL = "https://api.deepseek.com/v1"
$env:ZHIGENG_AI_MODEL = "deepseek-chat"
$env:ZHIGENG_AI_API_KEY = "sk-..."
python -m zhigeng
```

### 5. 让 AI 写一个监控

进入「监控」→「让 AI 写一个」：

1. 描述你想盯住的事，例如：“每个工作日收盘后，告诉我贵州茅台（600519）的收盘价和涨跌幅。”
2. 选择检查频率，或使用自定义 cron。
3. 点击「生成脚本」。AI 只生成预览，不执行。
4. 检查（也可以直接修改）`notify.json` 和 `check.py`，确认后点击「安装并启用」。

安装后会立即做第一次检查；之后按 cron 执行。

### 手机访问

默认只监听 `127.0.0.1`，只有本机能打开。要在这台电脑以外访问界面：

```bash
python -m zhigeng --host 0.0.0.0
```

终端会列出局域网地址。手机连接同一 Wi-Fi，打开该地址并输入登录令牌。`--no-auth` 只允许与 `127.0.0.1` / `localhost` / `::1` 一起使用。

> 通过局域网 HTTP 打开时，浏览器不会允许 PWA 安装和系统通知（不是安全上下文）。手机后台推送请优先使用 ntfy / Bark / 企业微信等外部渠道。要把界面安全地开放到外网，请在前面加 HTTPS 反向代理，或使用 Tailscale / Cloudflare Tunnel 之类的私有网络。

### Docker

```bash
docker compose up -d --build
docker compose logs -f zhigeng
```

日志里会显示登录令牌（除非你通过 `ZHIGENG_TOKEN` 指定了令牌）。数据保存在宿主机的 `./data`。生产环境如果直接暴露端口，请加 HTTPS 反向代理，并设置强随机 `ZHIGENG_TOKEN`。

### Windows 便携版

可发布的 Windows x64 产物是 `dist/Zhigeng-<version>-windows-x64.zip`，解压后双击 `Zhigeng.exe` 即可：

- 自动打开浏览器 `http://127.0.0.1:8765`，登录令牌显示在控制台窗口。
- 数据默认保存在 `%LOCALAPPDATA%\Zhigeng\data`，可用 `--data-dir` 指定其他目录。源码运行的默认数据目录仍然是项目下的 `data/`。
- exe 内置 Python 3.13 嵌入式运行时，用于执行 Python 监控脚本，因此用户不需要另外安装 Python；Node 脚本仍需要系统安装 Node.js。
- 启动参数照常可用，例如 `Zhigeng.exe --no-open --port 18765`。`--no-open` 会关闭自动打开浏览器。
- 打包版和 Docker/源码版使用同一份协议和界面；推送 `v*` 标签后由 GitHub Actions 构建 ZIP，并作为 GitHub Release 资产上传，不需要提交进 Git。

自己构建（需要联网安装 PyInstaller 和下载 Python 运行时）：

```powershell
powershell -ExecutionPolicy Bypass -File packaging\build_windows.ps1
```

构建脚本会创建 `.build-venv`，下载 Python embeddable 运行时，并生成 `dist/Zhigeng.exe` 和发布 ZIP。`.build-venv`、`build/`、`dist/` 都已被 `.gitignore` 忽略。PyInstaller 单文件 exe 偶尔会被杀毒软件误报；也可以直接使用源码或 Docker。应用及打包产物都不包含 AI Key、渠道令牌或用户数据，这些只保存在你的数据目录里。

打包后的快速验证：

```powershell
powershell -ExecutionPolicy Bypass -File packaging\smoke_test.ps1
```

这个脚本会启动 `dist/Zhigeng.exe`，检查内置模板，然后安装并运行一个不联网的监控源；它会确认监控脚本使用的是打包版内置的 Python，而不是误把 `Zhigeng.exe` 当成解释器。

### 其他启动参数

| 参数 | 说明 |
| --- | --- |
| `--host` | 监听地址，默认 `127.0.0.1` |
| `--port` | 监听端口，默认 `8765` |
| `--data-dir` | 数据目录；源码运行默认项目下 `data`，打包版默认用户数据目录 |
| `--no-auth` | 关闭登录认证，仅允许回环地址 |
| `--open` / `--no-open` | 启动后是否自动打开浏览器；打包版默认打开，源码运行默认不打开 |
| `--verbose` | 输出请求日志 |
| `--version` | 显示版本 |

`python app.py` 等价于 `python -m zhigeng`。

## 内置模板

| 模板 | 频率 | 首次运行 | 说明 |
| --- | --- | --- | --- |
| GitHub 服务状态 | 每 15 分钟 | 当前总体状态 + 事件数 | 数据来自 GitHub Status 公开 API；跟踪新事件、整体状态变化和恢复 |
| OpenAI 服务状态 | 每 15 分钟 | 当前总体状态 + 异常组件 | 数据来自 OpenAI Status 公开 API；跟踪新事件、整体状态变化和恢复 |
| Codex 额度重置 | 每 5 分钟 | 追踪已启用，记录当前基线 | 读取 [codex-reset.com](https://codex-reset.com/) 的公开 JSON feed，跟踪 Tibo 的 Codex / ChatGPT Work 全体重置公告；预告和确认都会通知 |
| A 股收盘价 | 工作日 15:10 | 一条收盘报告 | 数据来自东方财富公开行情接口；在 `config.secid` 里设置 `市场.代码` |

`examples/` 下有完全相同的四个 ZIP，可以直接用「导入 ZIP」测试，也可以下载后修改；其中 A 股模板的 `secid` 例如：

```text
1.600519  沪市（贵州茅台）
0.000001  深市（平安银行）
```

股票接口是第三方公开接口，不是投资建议，也不保证永远不变；如果字段变化，AI 可以根据报错重新写脚本。

## 让 AI 写监控

AI 引擎的工作方式：

1. 应用把固定的脚本协议、当前时区和已有监控 ID 一起作为系统提示词发给模型。
2. 模型返回一个 JSON，其中包含 `summary` 和 `files`（文件路径到文本内容的映射）。
3. 应用校验清单、路径、运行时、入口文件和 cron；用户选择的频率会覆盖模型自由发挥的频率。
4. 返回浏览器预览。你确认后，安装流程才会把包写到 `data/packages/<id>/`，注册监控，并**立即执行一次**。

提示词要求 AI：

- 只使用 Python 标准库（或 Node 内置模块）；
- 代码一次执行完毕，不写死循环，不读取包目录以外的本地文件；
- 网络请求设置超时和 User-Agent；
- 变化型监控把已通知事件存进 `state`，避免重复；定期报告在 `dedupeKey` 里加入日期/小时；
- 抓取失败时向 stderr 输出清楚中文错误并以非零状态退出，不编造数据；
- 只发送与需求相关的通知。

你可以直接使用内置提示词（完整内容在 [`zhigeng/ai.py`](zhigeng/ai.py) 的 `SYSTEM_PROMPT`），也可以让外部 AI 按下方协议生成 ZIP。

### 关于“GPT 又要重置了吗”

这里通常指的是 Codex / ChatGPT Work 全体付费用户的**全局额度重置**。这类重置一般由 OpenAI Codex 负责人 Thibault “Tibo” Sottiaux（X 上的 [@thsottiaux](https://x.com/thsottiaux)）在 X 上宣布。知更自带的「Codex 额度重置」模板会每 5 分钟读取社区追踪站 [codex-reset.com](https://codex-reset.com/) 的公开 JSON feed，检查 Tibo 新的重置相关公告，并通过已配置的渠道通知你。

需要注意：

- 这是**社区第三方追踪**，不是 OpenAI 官方 API。它只追踪 Tibo 的公开帖；如果官方通过别的渠道单独宣布，或者该追踪站停更，模板可能不知道。
- 模板默认只关注 `reset`（全局重置）事件；把监控 `设置` 里的 `config.include_banked` 改成 `true`，也会追踪 `credits`（banked 重置卡）消息。
- 它不读取你的账号用量。每个账号自己的 5 小时 / 每周用量重置时间仍然只能在 Codex 客户端或用量页面查看；普通 ChatGPT 聊天的额度也与 Codex / ChatGPT Work 的额度不同。
- 数据源地址和备用地址都在模板 `config` 里，可以自行替换；若追踪站改版，也需要更新脚本或让 AI 重写。

## 脚本包协议

### 包结构

```text
my-monitor.zip
├─ notify.json      清单（必须在根目录）
└─ check.py         入口脚本（或 check.js）
```

最多 80 个文件、单个文件 512 KB、解压后总大小 8 MB、ZIP 本身 5 MB。禁止绝对路径、`..`、符号链接、加密条目。同包内可以放辅助模块。

### `notify.json`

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
| `id` | 2–49 位小写字母、数字、连字符；作为主键和包目录名 |
| `name` / `description` / `version` | 展示信息 |
| `runtime` | `python` 或 `node` |
| `entry` | Python 必须是 `.py`；Node 必须是 `.js` / `.mjs` / `.cjs` |
| `schedule` | 五段 cron：分 时 日 月 周；例如 `*/15 * * * *`、`10 15 * * 1-5` |
| `timeoutSec` | 1–300 秒，默认 30 |
| `config` | 配置默认值；安装后可在界面里修改 |
| `secrets` | 需要用户填写的密钥名列表；只作为提示，实际值在界面里填写 |
| `dedupeWindowMin` | 相同 `dedupeKey` 的重复抑制窗口，分钟；0–43200，默认 720 |

### 运行器给脚本的输入

通过环境变量 `SIGNAL_CONTEXT` 传入一个 JSON：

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

`state` 是上次成功运行保存的内容，首次为 `{}`。`now` 按服务器的设置时区给出。上下文最大 24 KB，`state` 最大 16 KB，请不要把大量历史数据塞进状态里。

### 脚本的输出

成功时，**stdout 只能输出一个 JSON 对象**；调试信息请写 stderr：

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
  "state": { "lastTradeDate": "2026-12-15" },
  "summary": "本次检查的一句话结果"
}
```

- `title` 必填；`body`、`url`、`tags`、`dedupeKey` 可选。
- `priority` 只能是 `low` / `normal` / `high` / `urgent`。
- 每次最多 10 条通知。`url` 只允许 `http(s)`。
- 如果没有需要通知的事，返回 `notifications: []`，但可以继续保存 `state`。
- 退出码非 0、超时、stdout 不是合法 JSON，都会记为失败，不会推送误导性的“正常”通知。
- 应用还会按“相同标题 + 正文 + 链接”生成默认去重键，和显式 `dedupeKey` 一起用于去重。

一个最小 Python 脚本：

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

完整协议也可以在应用「设置」→「安全与数据」→「查看脚本包协议」里看到。

## 推送渠道

所有渠道都可以在界面上添加、编辑、启用/停用、删除和发送测试消息。测试消息不会写入收件箱。

| 类型 | 需要填写 | 说明 |
| --- | --- | --- |
| ntfy | topic；服务地址/令牌可选 | 手机安装 ntfy App 并订阅同一 topic |
| Bark | 设备密钥；服务地址可选 | iOS；也可以自建 Bark |
| Telegram | Bot Token、Chat ID | 通过 BotFather 创建机器人；国内网络通常需要自行解决连接问题 |
| 企业微信群机器人 | Webhook 地址 | 国内网络环境更友好 |
| 飞书群机器人 | Webhook 地址 | 使用自定义机器人 |
| 钉钉群机器人 | Webhook 地址；加签密钥可选 | 如果机器人安全设置选了“加签”，填写密钥 |
| 通用 Webhook | URL；附加请求头可选 | 向你的服务发送 JSON POST |

通用 Webhook 的通知负载：

```json
{
  "app": "zhigeng",
  "event": "notification",
  "test": false,
  "notification": {
    "id": "ntf_...",
    "sourceId": "github-status",
    "sourceName": "GitHub 服务状态",
    "title": "GitHub 已恢复正常",
    "body": "...",
    "url": "https://www.githubstatus.com/",
    "priority": "normal",
    "tags": ["github", "status"],
    "createdAt": "2026-12-15T09:00:00Z"
  }
}
```

### 浏览器提醒

在「设置」→「浏览器提醒」里可以开启系统通知，但它依赖页面每 15 秒轮询一次：**页面关闭后不会继续检查或提醒**。它适合在电脑上保持页面打开时作为辅助；手机后台推送请用上面的外部渠道。PWA 安装、Service Worker 和系统通知还要求 HTTPS 或 localhost。

## 安全与边界

### 登录与网络

- 默认监听 `127.0.0.1`，并对所有 API（除登录、会话、健康检查）要求登录。
- 默认生成随机令牌；`ZHIGENG_TOKEN` 可覆盖它，长度至少 8 个字符，建议使用高熵随机值。
- 浏览器使用 `HttpOnly; SameSite=Strict` Cookie；脚本客户端可以使用 `Authorization: Bearer <token>`。
- 修改类请求会检查 `Origin` 是否与 Host 一致。
- 启用登录（即没有使用 `--no-auth`）时，令牌是唯一的访问边界。请勿把服务直接暴露到公网而只依赖未加密的 HTTP。建议使用 HTTPS 反向代理、私有网络或 VPN。
- 登录令牌保存在 `data/access-token.txt` 时，请限制数据目录权限。

### 脚本执行

**知更不是沙箱。** 监控脚本以运行知更的操作系统用户权限执行，可以访问网络和该用户有权读写的文件。只导入你信任的脚本，并在安装前检查 AI 生成的代码。更稳妥的部署是为知更使用专用系统用户/容器/独立设备，并限制数据目录权限。

应用做的缓解措施：

- 脚本只会在 `SIGNAL_CONTEXT` 里收到自己的 `config`、`secrets` 和 `state`，不会继承服务端环境变量（如登录令牌、AI Key）；
- 每个脚本有超时；超时后尝试终止整个进程树；
- ZIP 包做路径穿越、大小、数量、符号链接和加密条目检查；
- 脚本入口和运行时白名单；
- AI 生成的包安装前必须经过预览确认。

但这些都不构成强安全隔离，不能防范同用户下的恶意文件访问。**请把监控脚本当成可执行代码对待。**

### 数据

数据默认在 `data/`：

```text
data/
├─ zhigeng.db              SQLite：监控、运行记录、通知、渠道、设置
├─ packages/<id>/          已安装脚本
└─ access-token.txt        登录令牌（文件模式）
```

AI API Key、渠道令牌、监控 `secrets` 都以明文形式存储在这个本地数据库中；备份请妥善保管。应用不会把 AI Key 回传浏览器，但在已登录界面里可以看到并编辑监控和渠道配置。

## 已知限制

- **不是沙箱**：见上一节。
- **浏览器提醒/后台**：只有页面保持打开时，浏览器提醒才会轮询；当前版本没有内置 Web Push / VAPID 服务端。真正的后台推送依赖外部渠道。
- **服务必须保持运行**：知更没有独立的系统定时任务，定时检查发生在服务进程内。电脑休眠或服务停止时不会检查；恢复后到期任务会补跑一次。
- **PWA 需要安全上下文**：通过局域网 HTTP 访问时可用普通网页界面，但无法安装 PWA 或使用系统通知。
- **通知列表**：界面只加载最近 100 条通知，没有分页和按源筛选（当前版本）。运行记录保留在数据库中，可删源清理。
- **AI 依赖外部 API**：需要 OpenAI 兼容的 Chat Completions 接口；模型质量会影响脚本质量，所以才有预览这一关。
- **账号专属信息**：全局 Codex / ChatGPT Work 重置公告可以由社区追踪，但每个账号自己的用量百分比、5 小时/每周窗口等私有数据没有公开 API；应用不会伪造这些数据。
- **第三方接口可能变化**：模板中的 GitHub / OpenAI / codex-reset.com / 东方财富接口都是外部服务；接口变更后脚本可能失败，需要修改或让 AI 重新生成。
- **单用户**：一个访问令牌对应一个实例，没有多用户隔离。
- **Python 时区数据**：若要把服务器时区切换到带夏令时的 IANA 时区（如 `Europe/London`）而系统缺少 `tzdata`，请安装 Python 的 `tzdata` 包；默认的 `Asia/Shanghai` 和 `UTC` 有内置固定偏移回退可用。
- **脚本语言**：内置运行器支持 Python 和 Node.js；提示词要求只用标准库，但没有在独立虚拟环境中强制隔离第三方包。

## 常见问题与排查

### 打开后看到的不是知更 / 图标像别的应用

先确认启动终端里显示的地址（默认 `http://127.0.0.1:8765`）并只在这个地址上输入登录令牌。如果终端提示“无法监听”，说明这个端口已被另一个程序占用；此时浏览器里显示的可能是那个程序，而不是知更。换一个端口启动即可：

```bash
python -m zhigeng --port 18765
```

如果你曾经把网页安装成 PWA，并且之前在同一地址装过别的应用或旧版本知更，可能出现“窗口是知更、图标/名称却像另一个应用”的情况。1.1.0 给 PWA 增加了独立的 manifest `id`（`/zhigeng/`）并更新了 Service Worker 缓存，但已经安装的 PWA 需要重装：

1. 在浏览器/系统应用列表里卸载旧的知更 PWA（或那个显示错误的 PWA）。
2. 打开浏览器设置，清除该站点（例如 `127.0.0.1:8765`）的站点数据/缓存。
3. 重新打开正确地址，必要时再安装一次 PWA。

如果显示的界面完全不是知更，请不要在上面输入登录令牌；把截图、实际地址和那个应用的名称发给我，才能判断是端口冲突、旧 PWA 身份冲突，还是其他情况。

### 浏览器提醒收不到

浏览器提醒只在 HTTPS 或 localhost 下可用，并要求页面保持打开；局域网 HTTP、手机浏览器、页面关闭时都不会后台提醒。手机后台通知请使用 ntfy、Bark 或群机器人等外部渠道，并先点“发送测试”。

### Codex 重置监控显示失败

这是第三方公开数据源。脚本会先请求中文 feed，再请求英文 feed；两个都失败时这次检查会记为失败。可以查看监控的“运行记录”和脚本日志，确认网络能否访问 `codex-reset.com`，或者在监控设置里把 `config.feed_url` / `config.fallback_feed_url` 换成可访问的地址。

## 测试

```bash
cd D:\project\zhigeng
python -m unittest discover -s tests -v
```

当前共有 **45** 个测试，覆盖：

- cron 解析、下次运行时间、工作日/闰日/星期语义；
- 脚本包清单、ZIP 路径穿越、大小/文件规则、导出与导入；
- 脚本运行、状态保存、超时、错误输出、环境变量隔离、去重、调度器触发；
- AI 生成（用本地 mock OpenAI 兼容接口）、ID 冲突处理、安装；
- Codex 重置模板的基线记录、新消息提醒、banked 开关、抓取失败处理；
- 各推送渠道的配置校验、请求格式、加签、错误处理，以及本地 Webhook/IM mock；
- HTTP API：登录、Cookie/Bearer、keep-alive、安装、运行、读取、删除、模板、渠道、CORS/Origin 校验、静态文件安全头、PWA manifest 身份和 Service Worker 缓存版本。
- 源码/打包两种模式下资源路径、数据目录和子进程 Python 解释器的选择（打包后不会被误当成脚本解释器）。

自动测试不需要外网。内置模板还分别用真实公开接口验证过：GitHub Status、OpenAI Status、codex-reset.com 和东方财富行情。界面用 Microsoft Edge（headless CDP）实际演练了登录、模板安装、AI 预览与安装、渠道添加/编辑/删除、监控设置保存/删除和移动端布局；本文截图即由这些演练生成。打包后的 `Zhigeng.exe` 也做过独立启动测试，并用其内置 Python 成功安装、运行了 GitHub 状态模板。

## GitHub Actions 与发布

仓库包含一条 CI 工作流：[`.github/workflows/ci.yml`](.github/workflows/ci.yml)。

| 任务 | 触发 | 内容 |
| --- | --- | --- |
| `test` | push、PR、手动 | Ubuntu / Windows × Python 3.11 / 3.12 / 3.13 运行 45 个单元测试，并检查 Python 与前端脚本语法 |
| `package-windows` | 测试通过后 | 构建 Windows 便携版，运行打包版冒烟测试，上传 ZIP 和 SHA256 到 Artifacts |
| `release` | `v*` 标签 | 创建或更新 GitHub Release，上传 Windows ZIP 和 SHA256 文件 |

标签必须与应用版本一致；例如 `__version__ = "1.1.0"` 对应 `v1.1.0`。发布新版本时：

```powershell
git tag v1.1.0
git push origin v1.1.0
```

运行结果见 [Actions](https://github.com/LoidInfinity/zhigeng/actions)。Windows 打包产物可在对应工作流的 Artifacts 中下载。

## 项目结构

```text
zhigeng/
├─ zhigeng/
│  ├─ server.py       HTTP 服务、认证、静态资源、API 路由
│  ├─ service.py      业务编排：安装、调度、运行、通知、渠道、AI
│  ├─ store.py        SQLite 数据访问
│  ├─ scheduler.py    后台调度线程
│  ├─ runner.py       脚本执行、环境构造、输出校验
│  ├─ package.py      ZIP/清单解析、校验、打包
│  ├─ cron.py         五段 cron
│  ├─ channels.py     渠道适配与消息格式
│  ├─ ai.py           AI 调用和系统提示词
│  ├─ runtime_paths.py 源码/打包模式的资源、数据目录和脚本解释器路径
│  └─ util.py         时间和 JSON 辅助
├─ web/               无框架前端、PWA manifest、Service Worker、图标
├─ templates/         内置监控脚本包
├─ examples/          内置模板对应的 ZIP 示例
├─ tests/             unittest 测试
├─ docs/screenshots/  界面截图
├─ packaging/
│  ├─ build_windows.ps1  Windows 便携版构建脚本
│  └─ smoke_test.ps1    打包版启动、模板和内置 Python 冒烟测试
├─ .github/workflows/ci.yml  测试、Windows 打包与标签发布工作流
├─ tools/make_icons.py  图标生成脚本（可选，需要 Pillow）
├─ tools/export_examples.py  从 templates 重新生成 examples/*.zip
├─ Dockerfile / docker-compose.yml
├─ start.bat
├─ app.py
└─ README.md
```

### 设计要点

- **SQLite + WAL**：每个数据库操作使用独立连接，避免阻塞脚本执行。
- **调度**：`sources.next_run_at` 保存 UTC 时间；后台线程每 3 秒检查到期项，先推进下次运行时间，再交给最多 4 个工作线程执行。手动执行和定时执行共用同一把 per-source 锁，避免重叠。
- **运行隔离**：每个脚本在包目录中启动子进程，仅获得自己的上下文；输入输出有大小限制；超时使用进程树终止。
- **定时语义**：日和周同时设置时，遵循标准 cron 的“满足任一”语义；`0` 和 `7` 都表示周日。
- **状态**：脚本返回的 `state` 会保存到数据库；即使脚本报错，上次成功状态也不会被破坏。
- **AI 生成**：使用 OpenAI 兼容 Chat Completions 的 JSON 模式；对不支持 `response_format` 的服务端会自动重试一次不带该字段的请求。

## 接下来的方向

如果这个原型符合你的使用方式，后面可以继续加：

- 基于 VAPID 的 Web Push，让手机 PWA 在页面关闭时也能收通知；
- 监控的导入/导出、备份恢复和多用户隔离；
- 更多现成连接器（RSS、GitHub 未读通知、邮件、日历）；
- 通知的搜索、分页和按来源/标签筛选；
- 可选的真正沙箱（容器、低权限账户、只读网络代理）。
