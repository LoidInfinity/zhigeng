# Android 应用

知更 Android 应用把 Python 后端、SQLite、调度器、Web 界面、内置模板和监控脚本执行环境一起打包进 APK，在手机本地运行。它不依赖电脑、远程服务器或 Linux 环境，也不需要单独安装 Python。

## 系统要求

- Android 10（API 29）或更高版本；
- 64 位设备（APK 包含 `arm64-v8a` 和 `x86_64`，常见现代手机使用 `arm64-v8a`）；
- 首次启动时需要允许通知权限，用于显示保持后台服务运行的系统通知。

当前 Android 安装包使用 debug 签名，用于预发布和功能验证，不是面向应用商店的生产签名。不同构建使用的 debug 签名可能不同；如果升级安装时系统提示签名冲突，需要先卸载旧版本（这会清除应用数据）。后续如果切换为正式签名，也需要先卸载旧版本再安装。

## 安装与启动

从 [Releases](https://github.com/LoidInfinity/zhigeng/releases) 下载 `Zhigeng-<version>-android-debug.apk`，或下载构建工作流产出的 `zhigeng-android-apk` Artifact。文件名相同的 `.sha256` 文件可用于校验完整性。

1. 在手机上允许浏览器或文件管理器安装未知来源应用。
2. 安装并打开「知更」。
3. 授予通知权限。应用会在本机启动后端服务和调度器，然后自动登录并打开收件箱。首次启动通常需要几秒。
4. 状态栏会显示一条「知更正在运行」的前台服务通知。应用在本地监听 `127.0.0.1:8765`，不会对局域网或公网开放。

Android 应用会自动读取本机生成的访问令牌并注入登录会话，正常使用不需要手动输入令牌。应用当前未注册开机自启动：**重启手机后，需要手动打开一次知更**，后台服务才会重新启动。

## 本地运行方式

Android 版并不只是连接远程服务的 WebView 客户端。应用内部运行完整的知更后端：

- Python 运行时由 [Chaquopy](https://chaquo.com/chaquopy/) 嵌入；
- 后端源码、前端资源和模板作为 APK assets 分发，启动时解压到应用私有目录；
- SQLite 数据库、监控配置、运行记录、通知和登录令牌都保存在应用私有目录；
- 一个前台服务保持本地 HTTP 服务和调度器运行；
- WebView 打开 `http://127.0.0.1:8765`，并通过本地会话 Cookie 自动登录。

应用进程内的服务监听回环地址。需要从其他设备访问时，仍应使用源码、Docker 或 Windows 版本，并按 README 的「手机访问」方式配置。

APK 的 `assets/licenses/` 目录随附 Python、Chaquopy 和本项目许可证文本。

## 与桌面版的行为差异

| 项目 | Android 版 |
| --- | --- |
| 监控脚本执行 | 在应用进程内串行执行 Python 脚本，不是独立 Python 子进程 |
| Node.js 脚本 | 不支持；导入或安装 Node 脚本会被拒绝，AI 生成也会被限制为 Python |
| 超时处理 | 通过向脚本线程异步抛出异常尽力中断；阻塞在原生调用中的脚本可能无法及时终止 |
| 并发 | 同时只执行一个监控脚本；桌面版默认可并行执行最多 4 个 |
| 环境隔离 | 脚本可以读取应用进程环境，隔离程度低于桌面版的独立子进程 |
| 状态栏通知 | 只有保持服务运行的前台通知 |
| 业务通知 | 继续使用「推送渠道」中配置的 ntfy、Bark、Telegram、企业微信、飞书、钉钉或 Webhook |
| 数据位置 | 应用私有存储；卸载应用会删除数据 |

Android 版不支持在系统锁屏后通过系统级定时器唤醒服务。前台服务会降低被系统回收的概率，但厂商省电策略、深度休眠和电池优化仍可能推迟定时检查。需要更准时的执行时，可在系统设置中允许知更在后台运行并关闭电池优化；不同厂商的设置入口不同。

监控脚本在 Android 上与应用共享同一个进程和文件权限，**不是沙箱**。只要脚本崩溃或调用 `os._exit()`，整个应用服务都会退出。只安装可信脚本；AI 生成向导仍会在执行前展示清单和代码。

## 数据与备份

应用数据位于 Android 的应用私有目录中，其中包括：

```text
files/data/zhigeng.db
files/data/packages/<id>/
files/data/access-token.txt
files/backend/           从 APK 解压的后端代码和前端资源
```

数据库包含 AI API Key、渠道密钥和监控配置，请按敏感数据保管。当前应用没有导出或备份入口，`allowBackup` 也已关闭；卸载应用或在系统设置中清除应用数据会删除这些内容。需要迁移时，应先在应用内重新配置，或通过安全的方式备份整个数据目录。

## 构建

Android 工程位于仓库的 `android/` 目录。构建需要：

- JDK 17；
- Android SDK，包含 Platform 35 和对应的 Build Tools；
- 与 Chaquopy 匹配的 Python 3.13（用于构建过程，不是手机运行时）；
- 仓库中已包含的 Gradle Wrapper（Gradle 8.9）。

在 Linux 或 macOS 上：

```bash
cd android
./gradlew assembleDebug
```

在 Windows 上：

```powershell
cd android
.\gradlew.bat assembleDebug
```

如果 `python` 不是 Python 3.13，可用 Gradle 属性指定解释器：

```bash
./gradlew assembleDebug -PzhigengBuildPython=/path/to/python3.13
```

生成的 APK 位于 `android/app/build/outputs/apk/debug/app-debug.apk`。应用版本号来自 `zhigeng/__init__.py`，不得与 Gradle 版本信息手动不同步。

## 测试

推送到 `main`、打 `v*` 标签或手动触发工作流时，CI 会构建 debug APK 并在 Android 模拟器上运行冒烟测试。测试会：

- 安装 APK 并启动应用；
- 等待前台服务和本地 Python HTTP 服务就绪；
- 通过回环 API 检查健康状态、访问令牌和四个内置模板；
- 通过 WebView 调试协议确认页面已自动登录并进入收件箱。

工作流使用模拟器运行 `android/smoke_test.sh`。也可以在已经启动的 Android 模拟器或调试用真机上手动运行：

```bash
bash android/smoke_test.sh
```

该脚本依赖 `adb`、`curl` 和 Python 3 的 `python3` 命令。它会安装并重启 debug APK，清理旧的启动错误记录，然后检查本地服务、内置模板和 WebView 页面。脚本要求应用是 debug 构建，因为需要使用 `adb shell run-as` 和 WebView 调试能力。

## 已知限制

- APK 目前使用 debug 签名，不适合直接作为正式生产签名发布。
- 只支持 Android 10 及以上、64 位 ABI。
- Node.js 监控脚本不可用。
- 脚本运行、超时和隔离能力弱于桌面版的独立子进程。
- 业务通知仍需要配置外部推送渠道，Android 版目前没有额外的原生通知渠道。
- 重启手机后不会自动启动后台服务。
- 系统电池优化和省电策略可能影响后台检查的准时性。
- 预览版通过 GitHub Releases 和 Actions Artifact 分发，尚未上架应用商店。
