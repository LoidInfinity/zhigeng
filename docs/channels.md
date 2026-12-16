# 通知渠道

在「推送渠道」中可以添加、编辑、启用/停用、删除渠道，并发送测试消息。测试消息不会写入收件箱。

所有已启用的渠道都可以接收通知；在单个监控的设置中也可以限制它只使用指定渠道。

## 支持的渠道

| 类型 | 需要填写 | 说明 |
| --- | --- | --- |
| ntfy | topic；服务地址或令牌可选 | 手机安装 ntfy App 并订阅同一 topic。公共服务器上请使用难以猜测的 topic 名称 |
| Bark | 设备密钥；服务地址可选 | iOS；也可以自建 Bark 服务 |
| Telegram | Bot Token、Chat ID | 通过 BotFather 创建机器人；国内网络通常需要自行解决连接问题 |
| 企业微信群机器人 | Webhook 地址 | 国内网络环境更友好 |
| 飞书群机器人 | Webhook 地址 | 使用自定义机器人 |
| 钉钉群机器人 | Webhook 地址；加签密钥可选 | 如果机器人安全设置选择「加签」，填写对应密钥 |
| 通用 Webhook | URL；附加请求头可选 | 向你的服务发送 JSON POST |

## 通用 Webhook

通知事件会以 JSON POST 发送到你配置的地址：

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

- `test` 为 `true` 时表示从「发送测试」触发的测试消息。
- 可以在渠道配置中附加自定义请求头，用于接收端的鉴权。
- 所有渠道和通知共享统一的优先级、标签和去重逻辑。

## 浏览器提醒

在「设置」→「浏览器提醒」中可以开启系统通知。浏览器提醒依赖页面保持打开，并会定期检查新通知：

- 页面关闭、标签页休眠或设备锁屏后不会继续提醒；
- 需要 HTTPS 或 localhost 的安全上下文，并需要用户授权通知权限；
- 它适合在桌面端保持页面打开时作为辅助提醒。

手机后台推送请使用 ntfy、Bark、Telegram、企业微信、飞书、钉钉或通用 Webhook。Android 应用同样使用这些外部渠道，应用自身只保留保持后台服务运行的系统通知。

## 排查

- 先点击「发送测试」确认渠道本身连通。
- 检查监控设置中是否选择了正确的渠道，以及渠道是否处于启用状态。
- Telegram 和部分公共服务的网络连通性可能受运行环境影响。
- 企业微信、飞书、钉钉的机器人安全设置（如加签、IP 白名单、关键词）需要与服务端配置一致。

如需添加新的通知渠道，开发方式见 [开发文档](development.md) 和 [贡献指南](../CONTRIBUTING.md)。
