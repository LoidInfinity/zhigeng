# 贡献指南

感谢你愿意改进知更。本文说明如何报告问题、提交代码和贡献监控模板。

## 开始之前

- 先搜索已有的 Issue 和 Pull Request，避免重复。
- 较大的功能或架构改动，建议先开 Issue 讨论方向，再开始实现。
- 参与本项目即表示你同意贡献内容按 [MIT License](LICENSE) 授权。

## 报告问题

在 GitHub Issues 中提交问题时，请尽量提供：

- 知更版本（`python -m zhigeng --version` 或 Release 包名）与运行方式（源码 / Docker / Windows 便携版 / Android 应用）；
- 操作系统、Python 版本；如果涉及 Node 脚本，也请提供 Node 版本；Android 问题请提供系统版本和 ABI（通常为 `arm64-v8a`）；
- 复现步骤、期望结果和实际结果；
- 相关日志或截图。

**请勿提交**登录令牌、AI API Key、渠道密钥、完整的 `data` 目录或 `zhigeng.db`。日志中也请先隐藏这些内容。

## 功能建议

欢迎提交使用场景和功能需求。请说明你想解决的问题、当前如何绕过，以及期望的交互方式；是否需要社区讨论，由维护者根据影响范围决定。

## 本地开发

要求 Python 3.11+。后端只使用 Python 标准库，不需要安装第三方运行时依赖。

```bash
git clone https://github.com/LoidInfinity/zhigeng.git
cd zhigeng
python -m zhigeng
```

启动后访问 `http://127.0.0.1:8765`，使用终端中显示的登录令牌登录。数据默认写入项目下的 `data/`。

## 运行测试

```bash
python -m unittest discover -s tests -v
node --check web/app.js
node --check web/sw.js
```

当前测试不访问外网，使用本地 mock 覆盖 AI 接口、Webhook 渠道、脚本运行和 HTTP API。详细的环境、架构和测试说明见 [开发文档](docs/development.md)。

Android 相关改动需要 JDK 17、Android SDK Platform 35 和 Python 3.13。构建和模拟器冒烟测试方式见 [Android 应用文档](docs/android.md#构建)。CI 会构建 debug APK 并在 Android 模拟器上运行冒烟测试。

## 提交监控模板

监控模板位于 `templates/<id>/`，每个目录包含：

```text
templates/my-monitor/
├─ notify.json
├─ check.py        # 或 check.js / check.mjs / check.cjs
└─ README.md       # 可选，说明配置和数据源
```

提交模板时请：

- 遵守 [监控脚本包格式](docs/monitor-packages.md) 的清单和输出约束；
- 使用公共、无需登录即可访问的数据源，或在 `secrets` 中声明必要的密钥；
- 为网络请求设置超时和 User-Agent；
- 在变化型监控中使用 `state` 和 `dedupeKey`，避免重复推送；
- 抓取失败时输出清晰的错误并返回非零退出码，不要伪造数据；
- 运行测试，并使用 `python tools/export_examples.py` 更新 `examples/` 下对应的 ZIP；
- 在模板 `README.md` 中注明数据来源限制和已知问题。

不要在模板中写死 API Key、Cookie 或其他私人凭据。

## 代码约定

- 保持后端只依赖 Python 标准库；新增运行时依赖需要先讨论。
- 前端不需要构建步骤，直接维护 `web/` 下的 HTML、CSS 和 JavaScript。
- Android 端只在 `android/` 下维护 Gradle 工程和 Java/WebView/前台服务代码；Python 后端和前端仍以仓库根目录的源码为准，AGP 构建时会把它们同步进 APK assets。
- 新增或修改 API、脚本包协议时，优先保持向后兼容；需要破坏性变更时先开 Issue。
- 涉及脚本执行、认证、路径校验或网络请求的改动，请同时补充安全方面的测试或说明。
- 界面、交互或协议变更请同步更新 README 和 `docs/`。
- 不要提交 `data/`、`dist/`、`.build-venv/`、`.gradle/`、`local.properties`、Android 构建输出、签名密钥、真实令牌或任何数据库文件。

## Pull Request

1. 从 `main` 创建分支，保持一次 PR 聚焦一个主题。
2. 补充或更新测试、文档。
3. 确认本地测试和前端语法检查通过；修改 Windows 打包相关内容时运行 `packaging/smoke_test.ps1`（需要先构建）；修改 Android 相关内容时运行 Gradle 构建，条件允许时在模拟器或真机上运行 `android/smoke_test.sh`。
4. 在 PR 描述中说明改动内容、测试方式和可能的影响。

CI 会在推送和 PR 时运行测试、Windows 打包和 Android APK 构建；推送、标签和手动触发时还会运行 Android 模拟器冒烟测试。具体任务见 [`.github/workflows/ci.yml`](.github/workflows/ci.yml)。

## 安全问题

如果发现可能被利用的漏洞，请不要在公开 Issue 中披露复现细节。请通过仓库的 GitHub Security Advisories 私下报告，或先联系维护者确认报告渠道。

## 许可证

本项目采用 [MIT License](LICENSE)。
