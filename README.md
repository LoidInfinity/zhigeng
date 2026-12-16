<p align="center">
  <img src="web/icons/icon-192.png" width="112" alt="知更图标">
</p>

<h1 align="center">知更 · Zhigeng</h1>

<p align="center"><strong>只让重要的事，来找你。</strong></p>

<p align="center">
  <a href="https://github.com/LoidInfinity/zhigeng/actions/workflows/ci.yml">
    <img src="https://github.com/LoidInfinity/zhigeng/actions/workflows/ci.yml/badge.svg" alt="CI">
  </a>
  <a href="LICENSE">
    <img src="https://img.shields.io/badge/license-MIT-blue.svg" alt="MIT License">
  </a>
</p>

知更是一个开源、自托管的个人通知聚合器：你用自然语言描述想关注的事情，AI 将其写成可导入的监控脚本；知更按计划执行、保存状态、抑制重复变化，并把结果送到站内收件箱和你选择的推送渠道。

后端只使用 Python 标准库，前端使用原生 HTML、CSS 和 JavaScript，不需要数据库服务或前端构建流程。它适合希望自己掌握数据和运行环境的个人用户。除了源码、Docker 和 Windows 便携版，知更也提供在手机本地完整运行的 Android 应用。

## 目录

- [功能](#功能)
- [界面](#界面)
- [快速开始](#快速开始)
- [Android 应用](#android-应用)
- [使用指南](#使用指南)
- [内置模板](#内置模板)
- [通知渠道](#通知渠道)
- [配置](#配置)
- [安全与隐私](#安全与隐私)
- [已知限制](#已知限制)
- [常见问题](#常见问题)
- [开发](#开发)
- [参与贡献](#参与贡献)
- [许可证](#许可证)

## 功能

- **AI 生成监控**：接入任意 OpenAI Chat Completions 兼容服务，支持 DeepSeek、OpenAI 等；生成后先预览清单和代码，确认后才安装执行。
- **模板与脚本包**：内置 GitHub 状态、OpenAI 状态、Codex 额度重置和 A 股收盘价监控；支持导入标准 ZIP 脚本包。
- **定时执行**：五段 cron，每个监控可独立启停、修改频率和手动执行。
- **状态与去重**：脚本返回的 `state` 保存到 SQLite；支持 `dedupeKey` 和应用级重复抑制窗口。
- **聚合收件箱**：已读/未读、优先级、来源、原始链接和运行记录。
- **多渠道通知**：ntfy、Bark、Telegram、企业微信、飞书、钉钉和通用 Webhook。
- **移动端体验**：响应式 Web 界面，支持 PWA 安装和浏览器提醒（需要 HTTPS 或 localhost）。
- **Android 本地应用**：APK 内嵌完整后端、SQLite、调度器和 Web 界面，在手机本地运行；启动时自动登录。
- **自托管**：支持源码、Docker 和 Windows 便携版运行，数据保存在本地。

## 界面

![收件箱](docs/screenshots/desktop-inbox.png)

![监控列表](docs/screenshots/desktop-sources.png)

![AI 生成后的脚本预览](docs/screenshots/desktop-ai-preview.png)

![推送渠道](docs/screenshots/desktop-channels.png)

<p>
  <img src="docs/screenshots/mobile-inbox.png" width="320" alt="手机收件箱">
  <img src="docs/screenshots/mobile-sources.png" width="320" alt="手机监控列表">
</p>

## 快速开始

### 环境要求

- Python 3.11 或更高版本；或 Docker；或 Windows x64 便携版；或 Android 10+ 手机。
- Node.js 仅在桌面/服务器版本运行 Node 监控脚本时需要；Android 版不支持 Node 脚本。

### 源码运行

```bash
git clone https://github.com/LoidInfinity/zhigeng.git
cd zhigeng
python -m zhigeng
```

Windows 下也可以双击 `start.bat` 启动。

首次启动后，终端会显示访问地址和登录令牌，例如：

```text
知更 0.2.0 - 只让重要的事来找你
打开页面: http://127.0.0.1:8765
登录令牌: xxxxxxxxxxxxxxxxxxxxxxxx
```

在浏览器打开显示的地址并输入令牌即可。令牌也会保存到数据目录的 `access-token.txt`。需要固定令牌时，可以在启动前设置环境变量 `ZHIGENG_TOKEN`。

### Docker

```bash
docker compose up -d --build
docker compose logs -f zhigeng
```

打开 `http://127.0.0.1:8765`，从日志或 `/data/access-token.txt`（宿主机为 `./data/access-token.txt`）获取登录令牌。数据保存在 `./data`。容器内的服务监听 `0.0.0.0:8765`。

### Windows 便携版

Windows x64 便携版从 [Releases](https://github.com/LoidInfinity/zhigeng/releases) 获取。解压后运行 `Zhigeng.exe`：

- 自动打开 `http://127.0.0.1:8765`，登录令牌显示在控制台窗口。
- 数据默认保存在 `%LOCALAPPDATA%\Zhigeng\data`，可用 `--data-dir` 修改。
- 内置 Python 运行时，Python 监控脚本不需要另外安装 Python；Node 脚本仍需 Node.js。
- 便携版未做代码签名，首次运行可能触发系统提示。

如果当前还没有可用的 Release，请使用源码或 Docker 运行；也可以按 [开发文档](docs/development.md#windows-打包) 自行构建。

### 登录

源码、Docker 和 Windows 版首次访问需要输入登录令牌。拿到令牌后，打开页面并输入即可；之后浏览器会通过 Cookie 保持登录。脚本或 API 客户端可以使用 `Authorization: Bearer <令牌>`。

Android 应用会自动读取本机令牌并创建登录会话，正常使用不需要手动输入。

## Android 应用

从 [Releases](https://github.com/LoidInfinity/zhigeng/releases) 下载 `Zhigeng-<version>-android-debug.apk`，或从构建工作流的 `zhigeng-android-apk` Artifact 获取。

- **本地完整运行**：APK 内嵌 Python 运行时、后端、SQLite、调度器、Web 界面和内置模板，不需要电脑或远程服务器。
- **系统要求**：Android 10 及以上、64 位设备。
- **首次使用**：授予通知权限后，应用会在 `127.0.0.1:8765` 启动本地服务并自动登录。重启手机后需要手动打开一次应用。
- **后台运行**：由前台服务保持本地调度，状态栏会显示一条常驻通知。
- **通知**：业务通知仍通过「推送渠道」里的 ntfy、Bark、Telegram 等外部渠道发送。Android 版目前不提供额外的原生通知渠道。
- **脚本限制**：Node.js 脚本不可用；Python 脚本在应用进程内串行执行，隔离和超时能力弱于桌面版。
- **签名**：当前 APK 使用 debug 签名，用于预发布验证。不同构建的签名可能不同，切换到正式签名时也需要先卸载旧版本。

完整的安装说明、数据位置、行为差异和构建方式见 [Android 应用文档](docs/android.md)。

## 使用指南

### 用 AI 创建监控

1. 打开「设置」→「AI 脚本引擎」，填写 OpenAI 兼容接口的 Base URL、模型和 API Key，然后点击「测试连接」。
2. 打开「监控」→「让 AI 写一个」，描述你想关注的事情，选择检查频率。
3. 点击「生成脚本」。这一步只返回代码预览，不会执行。
4. 检查清单和代码，确认后点击「安装并启用」。安装后会立即执行第一次检查，之后按 cron 运行。

DeepSeek 是默认提供方：

```text
Base URL: https://api.deepseek.com/v1
Model:    deepseek-chat
```

使用其他兼容服务时，只需替换 Base URL 和模型名。AI Key 保存在服务端数据目录中，不会回传到浏览器。

### 从模板或 ZIP 添加监控

- 打开「监控」→「模板库」，选择内置模板并点击「添加并运行」。
- 也可以用「导入 ZIP」直接导入一个监控脚本包。格式见 [监控脚本包](docs/monitor-packages.md)。
- 模板库中的模板也可以下载为 ZIP，修改后再导入。

### 配置通知

打开「推送渠道」添加渠道并发送测试消息。推荐先使用 ntfy：在手机上订阅自己的 topic，再在知更中填入相同的 topic。

之后新的监控通知会发送到已配置的渠道；每个监控可以单独选择要使用的渠道。所有渠道及通用 Webhook 格式见 [通知渠道](docs/channels.md)。

### 手机访问

如果希望在手机本地运行完整知更，请直接使用 [Android 应用](#android-应用)。下面的方式用于从其他设备访问已经在运行的知更服务。

默认服务只监听 `127.0.0.1`。需要从同一局域网内的手机访问时：

```bash
python -m zhigeng --host 0.0.0.0
```

启动后终端会列出局域网地址。手机连接同一 Wi-Fi 后打开地址并输入登录令牌。通过局域网 HTTP 访问时无法安装 PWA 或使用系统通知；手机后台推送请使用 ntfy、Bark 或群机器人等外部渠道。

需要从公网访问时，请在前面加 HTTPS 反向代理，或使用 Tailscale、Cloudflare Tunnel 等私有网络方案，不要直接将未加密的 HTTP 端口暴露到公网。

## 内置模板

| 模板 | 频率 | 首次运行 | 说明 |
| --- | --- | --- | --- |
| GitHub 服务状态 | 每 15 分钟 | 当前总体状态和事件数 | 读取 GitHub Status 公开 API，跟踪新事件、整体状态变化和恢复 |
| OpenAI 服务状态 | 每 15 分钟 | 当前总体状态和异常组件 | 读取 OpenAI Status 公开 API，跟踪新事件、整体状态变化和恢复 |
| Codex 额度重置 | 每 5 分钟 | 建立当前事件基线 | 读取 [codex-reset.com](https://codex-reset.com/) 的公开 JSON feed，跟踪 Codex / ChatGPT Work 全局额度重置公告 |
| A 股收盘价 | 工作日 15:10 | 发一条收盘报告 | 读取东方财富公开行情接口；`config.secid` 是 `市场.代码` |

`examples/` 目录中提供以上四个模板的 ZIP 文件，可以直接导入或修改。

### Codex 额度重置说明

这个模板跟踪的是 **Codex / ChatGPT Work 全体付费用户的全局额度重置**。数据来自社区追踪站 [codex-reset.com](https://codex-reset.com/)，不是 OpenAI 官方 API，主要覆盖 Tibo（[@thsottiaux](https://x.com/thsottiaux)）的公开重置公告。

- 默认只关注 `reset`（全局重置）事件；把监控设置中的 `config.include_banked` 改为 `true`，也会跟踪 `credits`（banked 重置卡）消息。
- 它不读取账号用量，也不包含每个账号自己的 5 小时 / 每周窗口数据；那些信息仍然只能在 Codex 客户端或用量页面查看。
- 数据源地址和备用地址都在模板 `config` 中，可以替换为其他可访问的地址。

### A 股收盘价说明

A 股模板的 `config.secid` 采用 `市场.代码` 格式：

```text
1.600519  沪市（贵州茅台）
0.000001  深市（平安银行）
```

行情来自第三方公开接口，仅作信息提醒，不构成投资建议；接口或字段变化时可能需要调整脚本。

## 通知渠道

在「推送渠道」中可以添加、编辑、启用/停用、删除渠道，并发送测试消息。测试消息不会写入收件箱。

| 类型 | 需要填写 | 说明 |
| --- | --- | --- |
| ntfy | topic；服务地址或令牌可选 | 手机安装 ntfy App 并订阅同一 topic |
| Bark | 设备密钥；服务地址可选 | iOS；也可以自建 Bark 服务 |
| Telegram | Bot Token、Chat ID | 通过 BotFather 创建机器人；国内网络可能需要代理 |
| 企业微信群机器人 | Webhook 地址 | 国内网络环境更友好 |
| 飞书群机器人 | Webhook 地址 | 使用自定义机器人 |
| 钉钉群机器人 | Webhook 地址；加签密钥可选 | 机器人安全设置选择「加签」时填写密钥 |
| 通用 Webhook | URL；附加请求头可选 | 向你的服务发送 JSON POST |

浏览器系统通知需要在「设置」→「浏览器提醒」中开启。它要求页面保持打开，并且只有在 HTTPS 或 localhost 下才能使用；页面关闭或设备锁屏后不会继续提醒。手机后台通知请使用上述外部渠道。

Android 应用中的业务通知也使用上述外部渠道：应用自身只保留保持后台服务运行的系统通知，不另行创建通知规则。

通用 Webhook 的通知负载格式、渠道配置细节和浏览器提醒说明见 [通知渠道文档](docs/channels.md)。

## 配置

### 启动参数

| 参数 | 说明 |
| --- | --- |
| `--host` | 监听地址，默认 `127.0.0.1` |
| `--port` | 监听端口，默认 `8765` |
| `--data-dir` | 数据目录；源码运行默认项目下 `data`，便携版默认用户数据目录 |
| `--no-auth` | 关闭登录认证，仅允许回环地址 |
| `--open` / `--no-open` | 启动后是否自动打开浏览器；便携版默认打开，源码运行默认不打开 |
| `--verbose` | 输出请求日志 |
| `--version` | 显示版本 |

`python app.py` 等价于 `python -m zhigeng`。

### 环境变量

| 变量 | 说明 |
| --- | --- |
| `ZHIGENG_TOKEN` | 指定登录令牌，至少 8 个字符；未设置时自动生成随机令牌 |
| `ZHIGENG_TZ` | 首次启动时的默认时区，之后可在界面修改；默认 `Asia/Shanghai` |
| `ZHIGENG_DATA_DIR` | 未通过 `--data-dir` 指定时的数据目录 |
| `ZHIGENG_PYTHON` | 执行 Python 监控脚本时使用的解释器；便携版默认使用内置 Python |
| `ZHIGENG_AI_BASE_URL` | AI 接口 Base URL；界面中保存的设置优先 |
| `ZHIGENG_AI_MODEL` | AI 模型名；界面中保存的设置优先 |
| `ZHIGENG_AI_API_KEY` | AI API Key；界面中保存的设置优先 |

### 数据目录

不同运行方式的数据目录：

- 源码运行：项目下的 `data/`
- Docker：宿主机项目下的 `./data`（容器内为 `/data`）
- Windows 便携版：`%LOCALAPPDATA%\Zhigeng\data`
- Android 应用：应用私有存储中的 `files/data/`；卸载应用会清除这些数据

目录结构：

```text
data/
├─ zhigeng.db              SQLite：监控、运行记录、通知、渠道、设置
├─ packages/<id>/          已安装的监控脚本包
└─ access-token.txt        自动生成的登录令牌
```

AI API Key、渠道密钥和监控 `secrets` 以明文形式存储在这个本地数据库中。备份或迁移时，先停止服务，再复制整个数据目录，并妥善保管副本。

Android 应用使用 APK 启动，固定监听 `127.0.0.1:8765`，不读取上面的命令行参数或环境变量。

## 安全与隐私

- **数据留在本地**：知更没有云端账户、遥测或外部数据库。监控配置、运行记录、通知和数据源密钥都在你的数据目录中。
- **默认仅本机可访问**：服务默认只监听 `127.0.0.1`，除健康检查和登录接口外都要求登录。浏览器使用 `HttpOnly; SameSite=Strict` Cookie，脚本客户端可使用 `Authorization: Bearer <令牌>`。
- **公网访问需要额外保护**：不要只依赖未加密的 HTTP 把服务暴露到公网。请使用 HTTPS 反向代理、VPN 或私有隧道，并使用高熵随机令牌。
- **监控脚本不是沙箱**：脚本以运行知更的同一操作系统用户权限执行，可以访问网络和该用户可读写的文件。只安装你信任的脚本；对来源不明的代码，使用专用系统用户、容器或独立设备运行。
- **AI 生成的代码需要检查**：安装前会在界面中展示清单和代码；请确认脚本的行为和外部请求后再启用。
- **数据源会收到请求**：监控脚本会访问其对应的第三方接口。使用 AI 生成时，你输入的需求描述和脚本协议会发送给你配置的 AI 服务商。

桌面和服务器版本中，脚本在独立子进程里运行，上下文只包含自己的 `config`、`secrets` 和 `state`，不继承服务端环境变量；每次运行有超时限制，超时后会终止子进程树。Android 版在应用进程内串行执行 Python 脚本，环境隔离和超时中断能力弱于桌面版。ZIP 导入会校验路径、大小、文件数量和加密条目；脚本入口和运行时按白名单校验。这些措施不能替代沙箱，请把监控脚本当作可执行代码对待。

## 已知限制

- 监控脚本不是沙箱，不能安全地执行不受信任的代码。
- 服务需要持续运行：定时检查发生在服务进程内，没有系统级 cron；服务停止或设备休眠时不会检查，恢复后到期任务会补跑一次。
- Android 版仅支持 Android 10+ 的 64 位设备，APK 目前为 debug 签名，且尚未上架应用商店。
- Android 版不支持 Node.js 监控脚本；Python 脚本在应用进程内串行执行，超时通过线程中断尽力实现。
- Android 版的业务通知仍需要配置外部渠道；重启手机后不会自动启动后台服务，系统电池优化也可能推迟后台检查。
- 单用户设计：一个实例使用一个登录令牌，没有多用户隔离。
- 浏览器提醒要求页面保持打开，并且只有 HTTPS 或 localhost 环境支持；当前没有内置 Web Push/VAPID 服务端。
- AI 生成依赖外部 OpenAI 兼容接口，模型质量会影响生成脚本的质量，因此安装前需要人工确认。
- 收件箱页面只加载最近 100 条通知，暂时没有分页和按来源筛选。
- 内置模板依赖第三方公开接口，接口或字段变化时脚本可能失败，需要调整或重新生成。
- Node 监控脚本需要桌面/服务器系统安装 Node.js；Android 版不支持 Node 脚本。

## 常见问题

### 手机在应用关闭后收不到通知？

知更的服务端会按计划运行，但「浏览器提醒」只在页面打开时轮询。页面关闭、手机锁屏后不会收到浏览器通知。请在「推送渠道」配置 ntfy、Bark、企业微信、飞书、钉钉或通用 Webhook。

Android 应用的情况相同：后台服务负责执行监控，业务通知需要外部渠道送达。

### 浏览器提醒为什么不起作用？

浏览器系统通知要求安全上下文（HTTPS 或 localhost）和用户授权，并且需要页面保持打开。局域网 HTTP 访问的页面没有这些能力。

### 端口 8765 已被占用怎么办？

换一个端口启动：

```bash
python -m zhigeng --port 18765
```

或者使用 `--data-dir`、`--port` 等参数启动多个互不影响的实例。

### 数据在哪里？如何备份？

数据保存在「数据目录」一节所列的位置。停止服务后复制整个数据目录即可完成备份；恢复时将其放回相同位置。数据库里包含 AI Key、渠道密钥和监控配置，请按敏感数据保管。

Android 版的数据位于应用私有目录，目前没有导出入口；卸载应用或清除应用数据会删除这些内容。

### Android 应用为什么不能运行 Node 脚本？

Android 版通过 Chaquopy 在应用进程内运行 Python，没有可直接启动的独立 Python 或 Node.js 子进程。为保证监控可以执行，Android 版只支持 Python 脚本；AI 生成和脚本包安装都会在 Android 上拒绝 Node 运行时。

### Android 应用和手机访问网站有什么区别？

Android 应用把完整后端和调度器放在手机本地，不需要电脑上的服务持续运行，也不需要输入登录令牌。用手机浏览器访问桌面或服务器上的知更，只是远程查看和操作那个服务。两者仍都使用推送渠道发送业务通知。

### 知更支持多用户吗？

当前版本是单用户设计。需要多个独立账号或团队隔离时，应为不同用户分别运行实例，或等待后续版本。

### Codex 重置监控为什么失败？

该模板读取第三方公开数据源，脚本会先请求中文 feed，再请求英文 feed；两个都失败时本次检查会记为失败。可以查看监控的运行记录和脚本日志，检查网络是否能够访问 `codex-reset.com`，或在监控设置中替换 `config.feed_url` / `config.fallback_feed_url`。

## 开发

本地运行要求 Python 3.11+。后端只用标准库，不需要安装额外依赖。

```bash
git clone https://github.com/LoidInfinity/zhigeng.git
cd zhigeng
python -m unittest discover -s tests -v
```

前端语法检查：

```bash
node --check web/app.js
node --check web/sw.js
```

Windows 便携版构建和打包版冒烟测试：

```powershell
powershell -ExecutionPolicy Bypass -File packaging\build_windows.ps1
powershell -ExecutionPolicy Bypass -File packaging\smoke_test.ps1
```

Android debug APK 需要 JDK 17、Android SDK Platform 35 和 Python 3.13，使用仓库内的 Gradle Wrapper 构建：

```bash
cd android
./gradlew assembleDebug
```

构建、模拟器冒烟测试和调试签名的说明见 [Android 应用文档](docs/android.md)。

架构、测试矩阵、CI 和发布流程见 [开发文档](docs/development.md)。监控脚本的作者请阅读 [监控脚本包格式](docs/monitor-packages.md)。

## 参与贡献

欢迎通过以下方式参与：

- **报告问题**：在 [GitHub Issues](https://github.com/LoidInfinity/zhigeng/issues) 中说明复现步骤、运行环境、Python/Node 版本和相关日志；请隐藏令牌和密钥。
- **提出建议**：提交功能需求或使用场景，说明希望解决的问题。
- **贡献代码**：通过 [Pull Request](https://github.com/LoidInfinity/zhigeng/pulls) 修复缺陷、改进文档、完善界面或增加通知渠道。
- **提交监控模板**：为新数据源编写脚本包，放入 `templates/<id>/` 并附上说明。

开始之前请阅读 [贡献指南](CONTRIBUTING.md)。提交代码前请运行测试，并确保 CI 通过。安全相关问题请不要在公开 Issue 中披露可利用细节。

## 许可证

本项目基于 [MIT License](LICENSE) 开源。
