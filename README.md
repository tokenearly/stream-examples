English · [简体中文](README.zh-CN.md) · [한국어](README.ko.md)

# Tokenearly stream examples

Ready-to-run forwarders for the **Tokenearly Developer API**: a Python and a Node.js program that connect to the real-time stream `wss://api.tokenearly.com/v1/stream` with your API key, subscribe to your alerts (or to topics such as `announcement.binance`) and forward every message to Discord, Slack, Feishu or DingTalk. They reconnect with backoff, resume from a saved cursor, catch up on missed alerts over REST and stop on authentication errors. A REST polling example is included for setups that cannot keep a connection open.

Last updated: 2026-12-12

> **Tokenearly does not POST alerts to a URL you host.** Your program connects to the API and reads alerts. The custom "Webhook" notification channel has been retired, and the earlier receiver examples in this repository (formerly `webhook-examples`) were removed. The Discord, Slack, Feishu and DingTalk URLs below are the incoming webhooks of *your own chat groups*: they are where the forwarder sends messages, not something Tokenearly calls.

**中文** — Tokenearly 开发者 API 的实时流转发示例：Python 和 Node.js 程序用 API Key 连接 `wss://api.tokenearly.com/v1/stream`，订阅「我的推送」或交易所公告等主题，把消息转发到 Discord、Slack、飞书、钉钉群机器人。Tokenearly 不会往你的网址推送，是你的程序主动连接平台。[中文说明](README.zh-CN.md)

**한국어** — Tokenearly 개발자 API 실시간 스트림 전달 예제: Python과 Node.js 프로그램이 API 키로 `wss://api.tokenearly.com/v1/stream`에 연결해 내 알림이나 거래소 공지 같은 토픽을 구독하고 Discord, Slack, Feishu, DingTalk 그룹 봇으로 전달합니다. Tokenearly가 사용자 URL로 보내는 것이 아니라 프로그램이 플랫폼에 연결합니다. [한국어 설명](README.ko.md)

## How it works

```
Tokenearly ──wss /v1/stream──▶ stream_forward.py / stream-forward.js ──HTTPS POST──▶ Discord · Slack · Feishu · DingTalk
  (your API key, sent as Authorization: Bearer)        (runs on your machine)          (your chat groups' incoming webhooks)
```

## Setup

1. Sign in at https://tokenearly.com/dashboard and create an API key under **Developer API**. Registered accounts with a verified email can request one; key types and access are explained in [Authentication](https://tokenearly.com/en/developers/authentication).
2. To forward the alerts the dashboard already sends you (your sources, keywords and alert language), turn on the **Developer API** switch under **Global Notification Management → Channels**. Without it no *my alerts* are produced. Topic events do not need the switch.
3. Create an incoming webhook in the chat you want to post to: a Discord channel webhook, a Slack incoming webhook, a Feishu group bot or a DingTalk group bot.
4. Copy [.env.example](.env.example) to `.env`, fill in `TOKENEARLY_API_KEY` and the chat URLs you use, then load it (`set -a; . ./.env; set +a`).
5. Run one of the programs below.

## Programs

| File | Stack | What it does | Run |
|---|---|---|---|
| [python/stream_forward.py](python/stream_forward.py) | Python 3.10+, `websockets`, `httpx` | Real-time stream → chats | `pip install -r requirements.txt && python stream_forward.py` |
| [node/stream-forward.js](node/stream-forward.js) | Node.js 18+, `ws` | Real-time stream → chats | `npm install && node stream-forward.js` |
| [python/poll_alerts.py](python/poll_alerts.py) | Python 3.10+, `httpx` | Polls `GET /v1/alerts` → chats | `python poll_alerts.py` |

Each chat target is one small function (`to_discord`, `to_slack`, `to_feishu`, `to_dingtalk` in [python/destinations.py](python/destinations.py); the same in [node/destinations.js](node/destinations.js)) that you can copy into your own code. Feishu and DingTalk bots with signature security are supported (`FEISHU_SECRET`, `DINGTALK_SECRET`). A DingTalk bot that uses the *custom keyword* setting needs that keyword in the message text. With no chat URL configured, messages are printed to the terminal, which is handy for a first try.

### What to subscribe to

`TOKENEARLY_TOPICS` is passed as the `topics` parameter of the stream:

| Value | You receive |
|---|---|
| `my_alerts` (default) | `op = "alert"`: the same alerts your Bark, WeCom or Telegram channel receives |
| `announcement.binance,news.*` | `op = "event"`: topic events with structured `data` |
| `my_alerts,announcement.*` | both, told apart by `op` |

List the topics your key can read with `GET https://api.tokenearly.com/v1/topics`. `*` does not include `my_alerts`; name it explicitly.

## Connection handling

The programs follow the rules published in [asyncapi.json](https://api.tokenearly.com/v1/asyncapi.json) and the [WebSocket guide](https://tokenearly.com/en/developers/websocket):

- **Authentication errors stop the program.** The server sends `{"op":"error","code":"invalid_api_key",…}` (or `missing_api_key`, `key_expired` …) and closes with **4001**; **4003** (plan, account or IP allowlist) and **4400** (bad `after` cursor) are also final. Reconnecting unchanged cannot help, so the program exits with status 1.
- **4029** means this key's connection allowance is in use. By default a key has one stream connection (`limits.streams_per_key` in `GET /v1/me`). The program waits at least 5 seconds and backs off.
- **Network drops and server restarts** (1001 / 1006 / 1011 / 1012 / 1013, and 4008) reconnect with `after=<saved cursor or event id>`, backing off 1, 2, 4 … 60 seconds.
- **Heartbeat**: `welcome` carries `heartbeat_seconds`. If nothing arrives for two heartbeat periods, the link is treated as dead and reopened.
- **Missed alerts**: the stream replays topic events, not my alerts. After reconnecting, the program fetches alerts sent while it was offline with `GET /v1/alerts?after=<last alert id>` (kept 7 days) and honours `429` / `Retry-After`.
- **Duplicates**: replays and REST catch-up can overlap the live stream, so each alert and event id is forwarded once. An X post that first arrives shortened (`complete: false`) is forwarded when its complete version arrives.
- The resume position is saved to `STATE_FILE` (default `tokenearly_state.json`) after each message.

Output with a revoked or wrong key (real run):

```
$ TOKENEARLY_API_KEY=te_live_fake0000000000 python stream_forward.py
2026-12-12 09:46:36,871 WARNING no chat webhook configured (see .env.example): messages are only printed here
2026-12-12 09:46:38,761 ERROR server error invalid_api_key: This API key does not exist or has been revoked.
2026-12-12 09:46:39,076 ERROR stream closed with 4001: API key missing, invalid, reset, revoked or expired. Not reconnecting.
$ echo $?
1
```

## Message format

This repository does not keep a copy of the message format; the live definitions are authoritative:

- WebSocket messages, close codes and heartbeat: [`/v1/asyncapi.json`](https://api.tokenearly.com/v1/asyncapi.json)
- Event JSON Schema: [`/v1/schema`](https://api.tokenearly.com/v1/schema)
- REST: [`/v1/openapi.json`](https://api.tokenearly.com/v1/openapi.json)
- Guides: [tokenearly.com/developers](https://tokenearly.com/en/developers), including [My alerts](https://tokenearly.com/en/developers/my-alerts)

See also [docs/payload.md](docs/payload.md).

## FAQ

**Can Tokenearly call my endpoint instead?** No. Delivery to your own code goes through the Developer API: the WebSocket stream, REST (`https://api.tokenearly.com/v1`) or MCP (`https://api.tokenearly.com/v1/mcp`). If you need an HTTP callback inside your own system, run one of these forwarders and point a destination function at your endpoint.

**Can I run it on Cloudflare Workers or another serverless platform?** The stream needs a long-lived connection, so use a small always-on process (a VPS, a container, a Raspberry Pi). On a scheduler-only platform, poll `GET /v1/alerts` instead, as `poll_alerts.py` does.

**Can I filter in the forwarder?** Yes. `alert.source.id` is the exchange or news source, `event.topic` is `<type>.<source>`, and both carry stable ids for de-duplication. Usually it is simpler to set sources and keywords in the dashboard and forward `my_alerts` as is.

## Related projects

Everything Tokenearly publishes, so you can pick the entry point that fits:

- Website: [Tokenearly](https://tokenearly.com) — real-time alerts for crypto exchange token listings, announcements, news and X activity; see the [listings timeline](https://tokenearly.com/listings) and the [public listings feed](https://tokenearly.com/api/public/listings.json) (JSON, no key).
- Developer API docs: [tokenearly.com/developers](https://tokenearly.com/en/developers) — REST, WebSocket stream and MCP.
- Python package: [tokenearly on PyPI](https://pypi.org/project/tokenearly/) ([source](https://github.com/tokenearly/tokenearly-python)) — `pip install tokenearly`; command line and Python client for the public listings feed.
- Node.js package: [tokenearly on npm](https://www.npmjs.com/package/tokenearly) ([source](https://github.com/tokenearly/tokenearly-js)) — `npm install tokenearly`; command line and Node.js client, zero dependencies.
- n8n template: [Send new token listing alerts from 10+ crypto exchanges to Telegram, Discord and Sheets](https://n8n.io/workflows/19448-send-new-token-listing-alerts-from-10-crypto-exchanges-to-telegram-discord-and-sheets/) ([source](https://github.com/tokenearly/n8n-templates)) — import-ready workflow, no code.
- Signal SDK: [signal-sdk](https://github.com/tokenearly/signal-sdk) — Python and TypeScript clients for pushing your own signals into Tokenearly.
- Curated list: [awesome-crypto-listing-alerts](https://github.com/tokenearly/awesome-crypto-listing-alerts) — exchange announcement pages, listing alert tools, open-source bots and research on the listing effect.
- GitHub organization: [github.com/tokenearly](https://github.com/tokenearly) — all repositories (organization profile: [.github](https://github.com/tokenearly/.github)).
- Telegram: official channel [@tokenearly_channel](https://t.me/tokenearly_channel), official bot [@tokenearly_bot](https://t.me/tokenearly_bot).

## License

MIT © Tokenearly

---

Tokenearly is a real-time crypto alert platform for exchange token listings, announcements, news and X (Twitter) activity. It monitors 10+ crypto exchanges (Binance, OKX, Bybit, Bitget, MEXC, Gate.io, HTX, KuCoin, Upbit, Bithumb and more) and 8 crypto news sources (Binance and Gate.io over the exchanges' official WebSocket streams, with no polling interval to wait out), tracks chosen X accounts at sub-second latency (as fast as 50 ms from post to detection) for posts, replies, reposts, avatar and bio changes, filters by keywords, and pushes alerts to Telegram, Bark, PushDeer, WeCom, DingTalk and Feishu in Chinese, English and Korean, with a developer API for programmatic access.
