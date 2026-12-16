# 开发文档

本文面向参与开发、构建和发布版本的人。使用方式见 [README](../README.md)，贡献流程见 [CONTRIBUTING](../CONTRIBUTING.md)。

## 技术栈

- 后端：Python 3.11+，只用标准库；SQLite 存储数据。
- 前端：原生 HTML、CSS、JavaScript，无构建步骤。
- 脚本运行时：Python 或 Node.js。
- 部署：Windows 便携版、Docker 或源码运行。

后端没有运行时第三方依赖。Node.js 仅在运行 Node 监控脚本和执行前端语法检查时需要；`tzdata` 仅在需要带夏令时的 IANA 时区且系统没有时区数据库时可选安装。

## 本地开发

```bash
git clone https://github.com/LoidInfinity/zhigeng.git
cd zhigeng
python -m zhigeng
```

默认访问地址是 `http://127.0.0.1:8765`，登录令牌显示在终端并保存到 `data/access-token.txt`。使用 `--no-auth` 可在仅本机访问时关闭认证。

## 项目结构

```text
zhigeng/
├─ zhigeng/
│  ├─ server.py         HTTP 服务、认证、静态资源、API 路由
│  ├─ service.py        业务编排：安装、调度、运行、通知、渠道、AI
│  ├─ store.py          SQLite 数据访问
│  ├─ scheduler.py      后台调度线程
│  ├─ runner.py         脚本执行、环境构造、输出校验
│  ├─ package.py        ZIP/清单解析、校验、打包
│  ├─ cron.py           五段 cron
│  ├─ channels.py       渠道适配与消息格式
│  ├─ ai.py             AI 调用与系统提示词
│  ├─ runtime_paths.py  源码/打包模式的资源、数据目录和脚本解释器路径
│  └─ util.py           时间和 JSON 辅助
├─ web/                 前端、PWA manifest、Service Worker 和图标
├─ templates/           内置监控脚本包
├─ examples/            内置模板对应的 ZIP 示例
├─ tests/               unittest 测试
├─ docs/                开发、脚本包和渠道文档
├─ packaging/
│  ├─ build_windows.ps1  Windows 便携版构建脚本
│  └─ smoke_test.ps1     打包版启动、模板和内置 Python 冒烟测试
├─ tools/               图标生成与示例 ZIP 导出脚本
├─ .github/workflows/   CI、打包和发布工作流
├─ Dockerfile / docker-compose.yml
├─ start.bat
├─ app.py
├─ README.md
├─ CONTRIBUTING.md
└─ LICENSE
```

## 核心设计

- **SQLite + WAL**：每个数据库操作使用独立连接，避免阻塞脚本执行。
- **调度**：`sources.next_run_at` 保存 UTC 时间；后台线程每 3 秒检查到期项，先推进下次运行时间，再交给最多 4 个工作线程执行。手动执行和定时执行共用 per-source 锁，避免重叠。
- **运行隔离**：每个脚本在包目录中启动子进程，只获得自己的上下文；输入输出有大小限制；超时后终止进程树。
- **定时语义**：日和星期同时设置时，遵循标准 cron 的「满足任一」语义；`0` 和 `7` 都表示周日。
- **状态**：脚本返回的 `state` 保存到数据库；脚本失败时保留上一次成功状态。
- **AI 生成**：使用 OpenAI 兼容的 Chat Completions JSON 模式；服务端不支持 `response_format` 时，会自动重试一次不带该字段的请求。

## 测试

```bash
python -m unittest discover -s tests -v
node --check web/app.js
node --check web/sw.js
```

当前共有 **45** 个测试，覆盖：

- cron 解析、下次运行时间、工作日/闰日和星期语义；
- 脚本包清单、ZIP 路径穿越、大小与文件数量限制、导出和导入；
- 脚本运行、状态保存、超时、错误输出、环境变量隔离、去重和调度器触发；
- AI 生成（使用本地 mock OpenAI 兼容接口）、ID 冲突处理和安装；
- Codex 重置模板的基线记录、新消息提醒、banked 开关和抓取失败处理；
- 各推送渠道的配置校验、请求格式、加签、错误处理和本地 Webhook/IM mock；
- HTTP API：登录、Cookie/Bearer、keep-alive、安装、运行、读取、删除、模板、渠道、CORS/Origin 校验、静态文件安全头和 PWA 资源；
- 源码/打包两种模式下资源路径、数据目录和子进程 Python 解释器的选择。

自动测试不需要访问外网。

## CI 与发布

工作流位于 [`.github/workflows/ci.yml`](../.github/workflows/ci.yml)，在推送、Pull Request、`v*` 标签和手动触发时运行。

| 任务 | 内容 |
| --- | --- |
| `test` | 在 Ubuntu 和 Windows 上，用 Python 3.11 / 3.12 / 3.13 运行测试，并检查 Python 与 JavaScript 语法 |
| `package-windows` | 测试通过后构建 Windows 便携版，运行打包版冒烟测试，生成 SHA256，并把 ZIP 和校验文件上传为 Artifact |
| `release` | 推送 `v*` 标签后创建或更新 GitHub Release，并附上 ZIP 与 SHA256；`0.x` 版本标记为 Pre-release |

说明：

- 版本标签必须与 `zhigeng/__init__.py` 中的 `__version__` 一致。例如版本为 `0.1.0` 时推送 `v0.1.0`。`0.x` 版本会自动标记为 GitHub Pre-release，`1.0.0` 及之后为正式版本。
- 本仓库使用 SHA-256 Git 对象格式，`actions/checkout` 需要 v6.0.3 或更高版本。
- Windows 产物名称为 `Zhigeng-<version>-windows-x64.zip`，其中包含 `Zhigeng.exe`、README 和 Python 许可证。
- 测试失败时，工作流会把单元测试输出的末尾作为 GitHub Annotation 显示。

## Windows 打包

Windows 便携版由 PyInstaller 生成。构建脚本会创建 `.build-venv`，下载 Python embeddable 运行时，并通过 PyInstaller 打包 `web/`、`templates/` 和内嵌 Python。

```powershell
powershell -ExecutionPolicy Bypass -File packaging\build_windows.ps1
```

产物：

- `dist/Zhigeng.exe`
- `dist/Zhigeng-<version>-windows-x64.zip`

构建后运行冒烟测试：

```powershell
powershell -ExecutionPolicy Bypass -File packaging\smoke_test.ps1
```

冒烟测试会启动打包后的 exe，检查内置模板，安装并运行一个不联网的监控源；它会确认监控脚本使用的是打包版内置的 Python，而不是把 `Zhigeng.exe` 当成解释器。

`build_windows.ps1` 需要联网安装构建工具和下载 Python 运行时。`.build-venv/`、`build/`、`dist/` 已被 `.gitignore` 忽略，不应提交到仓库。PyInstaller 单文件 exe 可能被某些杀毒软件误报；源码运行和 Docker 构建不受影响。

## Docker

```bash
docker compose up -d --build
docker compose logs -f zhigeng
```

镜像基于 `python:3.13-slim`，安装 `ca-certificates` 和 `tzdata`，数据目录映射到宿主机的 `./data`。容器内监听 `0.0.0.0:8765`，登录令牌在日志或 `./data/access-token.txt` 中。
