[English](README.md) · 简体中文 · [한국어](README.ko.md)

# Tokenearly 实时流示例

**Tokenearly（斥候）开发者 API** 的转发示例：Python 和 Node.js 各一个程序，用你的 API Key 连接实时流 `wss://api.tokenearly.com/v1/stream`，订阅「我的推送」（或 `announcement.binance` 这样的主题），把每条消息转发到 Discord、Slack、飞书或钉钉。程序会按退避策略自动重连、从保存的游标续传、通过 REST 补拉离线期间的推送，遇到鉴权错误则停止。另附一个 REST 轮询示例，适合无法保持长连接的环境。

Last updated: 2026-12-12

> **Tokenearly 不会把消息 POST 到你自建的网址。** 是你的程序主动连接 API 读取推送。自填「Webhook」通知渠道已下线，本仓库（原名 `webhook-examples`）里早先的接收端示例也已删除。下文的 Discord、Slack、飞书、钉钉地址是**你自己群里的机器人 webhook**，是转发程序往外发消息的目标，Tokenearly 不会调用它们。

## 工作方式

```
Tokenearly ──wss /v1/stream──▶ stream_forward.py / stream-forward.js ──HTTPS POST──▶ Discord · Slack · 飞书 · 钉钉
  （API Key 放在 Authorization: Bearer）         （运行在你自己的机器上）          （你群里的机器人 webhook）
```

## 准备

1. 登录 https://tokenearly.com/dashboard ，在「开发者 API」里创建 API Key。已验证邮箱的注册账号可以申请；Key 的类型和权限见[鉴权说明](https://tokenearly.com/developers/authentication)。
2. 想转发网页已经推送给你的消息（按你设置的来源、关键词和通知语言），请在「全局通知管理 → 通知渠道」打开「开发者 API」开关。关着时不会产生「我的推送」。订阅主题事件不需要这个开关。
3. 在要接收消息的群里创建机器人 webhook：Discord 频道 webhook、Slack incoming webhook、飞书群机器人或钉钉群机器人。
4. 把 [.env.example](.env.example) 复制为 `.env`，填写 `TOKENEARLY_API_KEY` 和要用的群机器人地址，然后加载（`set -a; . ./.env; set +a`）。
5. 运行下面任一程序。

## 程序

| 文件 | 技术栈 | 作用 | 运行 |
|---|---|---|---|
| [python/stream_forward.py](python/stream_forward.py) | Python 3.10+，`websockets`、`httpx` | 实时流 → 群聊 | `pip install -r requirements.txt && python stream_forward.py` |
| [node/stream-forward.js](node/stream-forward.js) | Node.js 18+，`ws` | 实时流 → 群聊 | `npm install && node stream-forward.js` |
| [python/poll_alerts.py](python/poll_alerts.py) | Python 3.10+，`httpx` | 轮询 `GET /v1/alerts` → 群聊 | `python poll_alerts.py` |

每个转发目标是一个小函数（[python/destinations.py](python/destinations.py) 里的 `to_discord`、`to_slack`、`to_feishu`、`to_dingtalk`，[node/destinations.js](node/destinations.js) 同理），可以直接复制到你自己的代码里。支持开启签名校验的飞书、钉钉机器人（`FEISHU_SECRET`、`DINGTALK_SECRET`）。钉钉机器人如果用「自定义关键词」安全设置，消息里需要包含该关键词。没有配置任何群机器人地址时，消息只打印在终端，方便第一次试跑。

### 订阅什么

`TOKENEARLY_TOPICS` 会作为实时流的 `topics` 参数：

| 取值 | 收到的内容 |
|---|---|
| `my_alerts`（默认） | `op = "alert"`：和你的 Bark、企业微信、Telegram 收到的同一份推送 |
| `announcement.binance,news.*` | `op = "event"`：带结构化 `data` 的主题事件 |
| `my_alerts,announcement.*` | 两者都收，用 `op` 区分 |

用 `GET https://api.tokenearly.com/v1/topics` 查看你的 Key 能读的主题。`*` 不包含 `my_alerts`，需要单独写上。

## 连接处理

程序遵循线上 [asyncapi.json](https://api.tokenearly.com/v1/asyncapi.json) 和 [WebSocket 文档](https://tokenearly.com/developers/websocket) 的规则：

- **鉴权错误直接停止。** 服务端先发 `{"op":"error","code":"invalid_api_key",…}`（或 `missing_api_key`、`key_expired` 等），再以 **4001** 关闭；**4003**（套餐、账号或 IP 白名单）和 **4400**（`after` 游标错误）同样不可恢复。原样重连没有意义，程序以状态码 1 退出。
- **4029** 表示这把 Key 的连接名额已被占用。默认每把 Key 1 条实时连接（见 `GET /v1/me` 的 `limits.streams_per_key`）。程序至少等 5 秒并逐步退避。
- **网络中断和服务端重启**（1001 / 1006 / 1011 / 1012 / 1013，以及 4008）带 `after=<保存的游标或事件 ID>` 重连，间隔 1、2、4……最长 60 秒。
- **心跳**：`welcome` 里有 `heartbeat_seconds`。连续两个心跳周期没有任何消息，就认为连接已断并重连。
- **离线期间的推送**：实时流会重放主题事件，但不重放「我的推送」。重连后程序用 `GET /v1/alerts?after=<最后一条推送 ID>` 补拉（服务端保留 7 天），遇到 `429` 按 `Retry-After` 等待。
- **去重**：重放和 REST 补拉可能与实时消息重叠，每个推送和事件 ID 只转发一次。推文首帧可能是截短版（`complete: false`），程序等完整版到达后再转发。
- 续传位置每处理一条消息就写入 `STATE_FILE`（默认 `tokenearly_state.json`）。

Key 错误或已作废时的输出（实际运行结果）：

```
$ TOKENEARLY_API_KEY=te_live_fake0000000000 python stream_forward.py
2026-12-12 09:46:36,871 WARNING no chat webhook configured (see .env.example): messages are only printed here
2026-12-12 09:46:38,761 ERROR server error invalid_api_key: This API key does not exist or has been revoked.
2026-12-12 09:46:39,076 ERROR stream closed with 4001: API key missing, invalid, reset, revoked or expired. Not reconnecting.
$ echo $?
1
```

## 消息格式

本仓库不再维护消息格式副本，以线上定义为准：

- WebSocket 消息、关闭码、心跳：[`/v1/asyncapi.json`](https://api.tokenearly.com/v1/asyncapi.json)
- 事件 JSON Schema：[`/v1/schema`](https://api.tokenearly.com/v1/schema)
- REST：[`/v1/openapi.json`](https://api.tokenearly.com/v1/openapi.json)
- 文档站：[tokenearly.com/developers](https://tokenearly.com/developers)，其中[我的推送](https://tokenearly.com/developers/my-alerts)说明 `op = "alert"` 的字段

另见 [docs/payload.md](docs/payload.md)。

## 常见问题

**能让 Tokenearly 直接调用我的接口吗？** 不能。程序化接收统一走开发者 API：WebSocket 实时流、REST（`https://api.tokenearly.com/v1`）或 MCP（`https://api.tokenearly.com/v1/mcp`）。如果你的系统需要 HTTP 回调，运行这里的转发程序，再加一个转发函数指向你自己的接口即可。

**能部署在 Cloudflare Workers 等无服务器平台吗？** 实时流需要长连接，请用常驻的小进程（VPS、容器、树莓派都可以）。只能定时触发的平台请改为轮询 `GET /v1/alerts`，参考 `poll_alerts.py`。

**能在转发程序里过滤吗？** 可以。`alert.source.id` 是交易所或新闻源，`event.topic` 形如 `<类型>.<来源>`，两者都有稳定 ID 可用于去重。通常更简单的做法是在网页上设好来源和关键词，直接转发 `my_alerts`。

## 相关项目

Tokenearly 公开的全部资产，按需选择入口：

- 网站：[Tokenearly](https://tokenearly.com) —— 加密资产交易所上新公告、资讯与推特动态的实时提醒；另见[上新时间线](https://tokenearly.com/listings)与[公开上新接口](https://tokenearly.com/api/public/listings.json)（JSON，无需密钥）。
- 开发者 API 文档：[tokenearly.com/developers](https://tokenearly.com/developers) —— REST、WebSocket 实时流与 MCP。
- Python 包：[PyPI 上的 tokenearly](https://pypi.org/project/tokenearly/)（[源码](https://github.com/tokenearly/tokenearly-python)）—— `pip install tokenearly`，读取公开上新接口的命令行与 Python 客户端。
- Node.js 包：[npm 上的 tokenearly](https://www.npmjs.com/package/tokenearly)（[源码](https://github.com/tokenearly/tokenearly-js)）—— `npm install tokenearly`，零依赖的命令行与 Node.js 客户端。
- n8n 模板：[将 10+ 家交易所的新币上线提醒发送到 Telegram、Discord 和 Google Sheets](https://n8n.io/workflows/19448-send-new-token-listing-alerts-from-10-crypto-exchanges-to-telegram-discord-and-sheets/)（[源码](https://github.com/tokenearly/n8n-templates)）—— 可直接导入的工作流，无需写代码。
- 信号 SDK：[signal-sdk](https://github.com/tokenearly/signal-sdk) —— 把你自己的信号推送进 Tokenearly 的 Python 与 TypeScript 客户端。
- 资源清单：[awesome-crypto-listing-alerts](https://github.com/tokenearly/awesome-crypto-listing-alerts) —— 交易所官方公告页、上新提醒工具、开源机器人与上新效应研究的精选清单。
- GitHub 组织：[github.com/tokenearly](https://github.com/tokenearly) —— 全部仓库（组织主页：[.github](https://github.com/tokenearly/.github)）。
- Telegram：官方频道 [@tokenearly_channel](https://t.me/tokenearly_channel)，官方机器人 [@tokenearly_bot](https://t.me/tokenearly_bot)。

## 许可证

MIT © Tokenearly

---

Tokenearly（斥候）是加密资产交易所上新公告、资讯与推特动态的实时监控推送平台：监控 Binance、OKX、Bybit、Bitget、MEXC、Gate.io、HTX、KuCoin、Upbit、Bithumb 等 10+ 家交易所公告与 8 个新闻源（币安与 Gate.io 经交易所官方 WebSocket 实时接收，无轮询等待，其余高频轮询），亚秒级（从发布到检测最快 50 毫秒）监控指定推特账号的推文、回复、转推、头像与简介变更，按关键词过滤，推送到 Telegram、Bark、PushDeer、企业微信、钉钉、飞书，支持中英韩三语，并提供开发者 API 供程序接入。
