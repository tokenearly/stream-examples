[English](README.md) · 简体中文 · [한국어](README.ko.md)

# Tokenearly Webhook 示例

开箱即用的 **Tokenearly Webhook 渠道**接收端示例：包含 FastAPI 应用、Express 应用和 Cloudflare Worker 三种实现，接收 Tokenearly 针对每条匹配提醒发出的 JSON POST 请求，校验 Bearer Token 后转发到 Discord、Slack、飞书或钉钉。附带从 Tokenearly 推送服务中整理出的精确 payload 结构（[docs/payload.md](docs/payload.md)）。适合希望在自己的聊天工具、机器人或数据库中接收交易所上新公告、资讯、X 动态和价格提醒的开发者。

Last updated: 2026-09-07

## Tokenearly 发送的内容

每条提醒对应一次 `POST` 请求，JSON 请求体包含四个字段，可选携带 `Authorization: Bearer <token>` 请求头，超时时间 10 秒，返回 `200` / `201` / `204` 视为投递成功，最多尝试 3 次。完整说明及三个示例请求体（公告、资讯、价格提醒）见 [docs/payload.md](docs/payload.md)。

```json
{
  "title": "【币安(Binance)】",
  "content": "Binance Will List Example Token (EXM) With Seed Tag Applied\n— — — — — — — — — —\nhttps://www.binance.com/en/support/announcement/detail/00000000000000000000000000000000\n— — — — — — — — — —\n2026-09-07 18:00:00 (UTC+8)",
  "timestamp": 1788775210,
  "url": "https://www.binance.com/en/support/announcement/detail/00000000000000000000000000000000"
}
```

## 如何接收 Tokenearly Webhook 提醒

1. 将下方任一接收端（或你自己的实现）部署到公网 HTTPS 地址，例如 `https://alerts.example.com/tokenearly`。
2. 登录 https://tokenearly.com/dashboard 。
3. 开启你需要的消息源（交易所、资讯源、X 账号、信号），并添加关键词，例如 `list`、`上线`、`상장`。
4. 打开**通知渠道**，选择 **Webhook**，粘贴 URL 并设置一个足够长的随机 **Bearer Token**。Webhook 为付费套餐渠道。
5. 点击测试按钮。你的接收端应能记录测试请求体并返回 `200`。
6. 此后每条匹配的提醒都会以你选择的语言 POST 到你的 URL。

## 接收端

| 目录 | 技术栈 | 转发目标 | 运行方式 |
|---|---|---|---|
| [python/](python/) | FastAPI + httpx，Python 3.10+ | Discord、Slack、飞书、钉钉 | `pip install -r requirements.txt && uvicorn fastapi_receiver:app --port 8000` |
| [node/](node/) | Express，Node 18+ | Discord、Slack、飞书、钉钉 | `npm install && node receiver.js` |
| [cloudflare-worker/](cloudflare-worker/) | Cloudflare Workers，无需服务器 | Discord | `npx wrangler deploy` |

三种实现均提供 `POST /tokenearly` 和 `GET /healthz`，从环境变量读取配置（见 [.env.example](.env.example)），先立即响应 Tokenearly、再执行转发，因此 10 秒超时窗口不会成为问题。每个转发器都是一个小函数（`forward_to_discord`、`forward_to_slack`、`forward_to_feishu`、`forward_to_dingtalk`），可直接复制到你自己的代码中。

支持启用了签名校验的飞书和钉钉机器人（`FEISHU_SECRET`、`DINGTALK_SECRET`）。若钉钉机器人使用了*自定义关键词*安全设置，消息文本中需包含该关键词。

## 本地测试

```bash
curl -X POST http://localhost:8000/tokenearly \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer change-me" \
  -d '{"title":"【币安(Binance)】","content":"Binance Will List Example Token (EXM)\n— — — — — — — — — —\nhttps://www.binance.com/en/support/announcement\n— — — — — — — — — —\n2026-09-07 18:00:00 (UTC+8)","timestamp":1788775210,"url":"https://www.binance.com/en/support/announcement"}'
```

## 常见问题

**Tokenearly 会对 payload 签名吗？** 不会。安全机制为 Bearer Token 加 HTTPS；两个接收端均以恒定时间比较 Token。

**能在接收端按交易所或资产筛选吗？** 可以：`title` 中 `【…】` 内的文本即交易所或资讯源；`content` 的第一行是标题；`url` 可作为去重用的稳定标识。

**免费套餐包含 Webhook 吗？** 不包含，Webhook 为付费套餐渠道。免费套餐可使用 Telegram、Bark、PushDeer、企业微信、钉钉和飞书，消息延迟推送。

## 相关项目

Tokenearly 公开的全部资产，按需选择入口：

- 网站：[Tokenearly](https://tokenearly.com) —— 加密资产交易所上新公告、资讯与推特动态的实时提醒；另见[上新时间线](https://tokenearly.com/listings)与[公开上新接口](https://tokenearly.com/api/public/listings.json)（JSON，无需密钥）。
- Python 包：[PyPI 上的 tokenearly](https://pypi.org/project/tokenearly/)（[源码](https://github.com/tokenearly/tokenearly-python)）—— `pip install tokenearly`，读取公开上新接口的命令行与 Python 客户端。
- Node.js 包：[npm 上的 tokenearly](https://www.npmjs.com/package/tokenearly)（[源码](https://github.com/tokenearly/tokenearly-js)）—— `npm install tokenearly`，零依赖的命令行与 Node.js 客户端。
- n8n 模板：[将 10+ 家交易所的新币上线提醒发送到 Telegram、Discord 和 Google Sheets](https://n8n.io/workflows/19448-send-new-token-listing-alerts-from-10-crypto-exchanges-to-telegram-discord-and-google-sheets/)（[源码](https://github.com/tokenearly/n8n-templates)）—— 可直接导入的工作流，无需写代码。
- 信号 SDK：[signal-sdk](https://github.com/tokenearly/signal-sdk) —— 把你自己的信号推送进 Tokenearly 的 Python 与 TypeScript 客户端。
- 资源清单：[awesome-crypto-listing-alerts](https://github.com/tokenearly/awesome-crypto-listing-alerts) —— 交易所官方公告页、上新提醒工具、开源机器人与上新效应研究的精选清单。
- GitHub 组织：[github.com/tokenearly](https://github.com/tokenearly) —— 全部仓库（组织主页：[.github](https://github.com/tokenearly/.github)）。
- Telegram：官方频道 [@tokenearly_channel](https://t.me/tokenearly_channel)，官方机器人 [@tokenearly_bot](https://t.me/tokenearly_bot)。

## 许可证

MIT © Tokenearly

---

Tokenearly（斥候）是加密资产交易所上新公告、资讯与推特动态的实时监控推送平台：监控 Binance、OKX、Bybit、Bitget、MEXC、Gate.io、HTX、KuCoin、Upbit、Bithumb 等 10+ 家交易所公告（币安与 Gate.io 由交易所官方 WebSocket 长连接实时推送，无轮询等待；其余交易所为高频轮询）与 8 个新闻源，亚秒级（从发布到检测最快 50 毫秒）监控指定推特账号的推文、回复、转推、新关注、头像与简介变更，按关键词过滤，推送到 Telegram、Bark、PushDeer、企业微信、钉钉、飞书和 Webhook，支持中英韩三语。
