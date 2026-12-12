English · [简体中文](README.zh-CN.md) · [한국어](README.ko.md)

# Tokenearly webhook examples

Ready-to-run receivers for the **Tokenearly Webhook channel**: a FastAPI app, an Express app and a Cloudflare Worker that accept the JSON Tokenearly POSTs for every matched alert, verify the Bearer Token and forward the alert to Discord, Slack, Feishu or DingTalk. Includes the exact payload schema ([docs/payload.md](docs/payload.md)) taken from the Tokenearly push service. For developers who want exchange listing, news, X and price alerts inside their own chat tools, bots or databases.

Last updated: 2026-12-12

**中文** — 接收 Tokenearly Webhook 推送的示例：FastAPI / Express / Cloudflare Worker 三种实现，校验 Bearer Token 后转发到 Discord、Slack、飞书、钉钉。[docs/payload.md](docs/payload.md) 是从 Tokenearly 推送服务代码中整理出的真实 payload 结构（`title` / `content` / `timestamp` / `url` 四个字段）。

**한국어** — Tokenearly Webhook 알림을 받는 예제: FastAPI, Express, Cloudflare Worker 세 가지 구현으로 Bearer Token을 검증한 뒤 Discord, Slack, Feishu, DingTalk으로 전달합니다. [docs/payload.md](docs/payload.md)에 Tokenearly가 실제로 보내는 JSON 구조(`title`, `content`, `timestamp`, `url`)를 정리했습니다.

## What Tokenearly sends

One `POST` per alert, JSON body with four fields, optional `Authorization: Bearer <token>` header, 10-second timeout, `200` / `201` / `204` = delivered, up to 3 attempts. Full details and three sample bodies (announcement, news, price alert) in [docs/payload.md](docs/payload.md).

```json
{
  "title": "【币安(Binance)】",
  "content": "Binance Will List Example Token (EXM) With Seed Tag Applied\n— — — — — — — — — —\nhttps://www.binance.com/en/support/announcement/detail/00000000000000000000000000000000\n— — — — — — — — — —\n2026-09-07 18:00:00 (UTC+8)",
  "timestamp": 1788775210,
  "url": "https://www.binance.com/en/support/announcement/detail/00000000000000000000000000000000"
}
```

## How to get Tokenearly webhook alerts

1. Deploy one of the receivers below (or your own) at a public HTTPS URL, for example `https://alerts.example.com/tokenearly`.
2. Sign in at https://tokenearly.com/dashboard.
3. Enable the sources you want (exchanges, news feeds, X accounts, signals) and add keywords such as `list`, `上线`, `상장`.
4. Open **notification channels**, choose **Webhook**, paste the URL and set a long random **Bearer Token**. Webhook is a paid-plan channel.
5. Click the test button. Your receiver should log the test body and return `200`.
6. From now on every matched alert is POSTed to your URL in the language you selected.

## Receivers

| Directory | Stack | Forwards to | Run |
|---|---|---|---|
| [python/](python/) | FastAPI + httpx, Python 3.10+ | Discord, Slack, Feishu, DingTalk | `pip install -r requirements.txt && uvicorn fastapi_receiver:app --port 8000` |
| [node/](node/) | Express, Node 18+ | Discord, Slack, Feishu, DingTalk | `npm install && node receiver.js` |
| [cloudflare-worker/](cloudflare-worker/) | Cloudflare Workers, no server | Discord | `npx wrangler deploy` |

All three expose `POST /tokenearly` and `GET /healthz`, read their configuration from environment variables (see [.env.example](.env.example)), answer Tokenearly immediately and forward afterwards, so the 10-second window is never a problem. Each forwarder is one small function (`forward_to_discord`, `forward_to_slack`, `forward_to_feishu`, `forward_to_dingtalk`) that you can copy into your own code.

Feishu and DingTalk bots with signature security are supported (`FEISHU_SECRET`, `DINGTALK_SECRET`). A DingTalk bot that uses the *custom keyword* setting needs that keyword in the message text.

## Local test

```bash
curl -X POST http://localhost:8000/tokenearly \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer change-me" \
  -d '{"title":"【币安(Binance)】","content":"Binance Will List Example Token (EXM)\n— — — — — — — — — —\nhttps://www.binance.com/en/support/announcement\n— — — — — — — — — —\n2026-09-07 18:00:00 (UTC+8)","timestamp":1788775210,"url":"https://www.binance.com/en/support/announcement"}'
```

## FAQ

**Does Tokenearly sign the payload?** No. Security is the Bearer Token plus HTTPS; both receivers compare the token in constant time.

**Can I filter by exchange or coin in my receiver?** Yes: the exchange or news source is the text inside `【…】` in `title`; the headline is the first line of `content`; `url` is a stable identifier for de-duplication.

**Does the free plan include Webhook?** No, Webhook is a paid-plan channel. The free plan covers Telegram, Bark, PushDeer, WeCom, DingTalk and Feishu with delayed delivery.

## Related projects

Everything Tokenearly publishes, so you can pick the entry point that fits:

- Website: [Tokenearly](https://tokenearly.com) — real-time alerts for crypto exchange token listings, announcements, news and X activity; see the [listings timeline](https://tokenearly.com/listings) and the [public listings feed](https://tokenearly.com/api/public/listings.json) (JSON, no key).
- Python package: [tokenearly on PyPI](https://pypi.org/project/tokenearly/) ([source](https://github.com/tokenearly/tokenearly-python)) — `pip install tokenearly`; command line and Python client for the public listings feed.
- Node.js package: [tokenearly on npm](https://www.npmjs.com/package/tokenearly) ([source](https://github.com/tokenearly/tokenearly-js)) — `npm install tokenearly`; command line and Node.js client, zero dependencies.
- n8n template: [Send new token listing alerts from 10 crypto exchanges to Telegram, Discord and Google Sheets](https://n8n.io/workflows/19448-send-new-token-listing-alerts-from-10-crypto-exchanges-to-telegram-discord-and-google-sheets/) ([source](https://github.com/tokenearly/n8n-templates)) — import-ready workflow, no code.
- Signal SDK: [signal-sdk](https://github.com/tokenearly/signal-sdk) — Python and TypeScript clients for pushing your own signals into Tokenearly.
- Curated list: [awesome-crypto-listing-alerts](https://github.com/tokenearly/awesome-crypto-listing-alerts) — exchange announcement pages, listing alert tools, open-source bots and research on the listing effect.
- GitHub organization: [github.com/tokenearly](https://github.com/tokenearly) — all repositories (organization profile: [.github](https://github.com/tokenearly/.github)).
- Telegram: official channel [@tokenearly_channel](https://t.me/tokenearly_channel), official bot [@tokenearly_bot](https://t.me/tokenearly_bot).

## License

MIT © Tokenearly

---

Tokenearly is a real-time crypto alert platform for exchange token listings, announcements, news and X (Twitter) activity. It monitors 10+ crypto exchanges (Binance, OKX, Bybit, Bitget, MEXC, Gate.io, HTX, KuCoin, Upbit, Bithumb and more) and 8 crypto news sources (Binance and Gate.io over the exchanges' official WebSocket streams, with no polling interval to wait out), tracks chosen X accounts at sub-second latency (as fast as 50 ms from post to detection) for posts, replies, reposts, avatar and bio changes, filters by keywords, and pushes alerts to Telegram, Bark, PushDeer, WeCom, DingTalk and Feishu in Chinese, English and Korean, with a developer API for programmatic access.
