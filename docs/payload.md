# Message format

This repository no longer keeps a copy of the message format. The live definitions are the
single source of truth:

| What | Where |
|---|---|
| WebSocket messages (`welcome`, `event`, `alert`, `ping`, `error` …), close codes, heartbeat | [`https://api.tokenearly.com/v1/asyncapi.json`](https://api.tokenearly.com/v1/asyncapi.json) |
| Event JSON Schema (`announcement`, `news`, `signal`, `twitter`) | [`https://api.tokenearly.com/v1/schema`](https://api.tokenearly.com/v1/schema) |
| REST endpoints (`/v1/alerts`, `/v1/events`, `/v1/topics` …) | [`https://api.tokenearly.com/v1/openapi.json`](https://api.tokenearly.com/v1/openapi.json) |
| Guides: authentication, WebSocket, my alerts, errors | [tokenearly.com/developers](https://tokenearly.com/en/developers) (also [中文](https://tokenearly.com/developers), [한국어](https://tokenearly.com/ko/developers)) |

Two kinds of message reach a stream connection:

- `op = "alert"`: **my alerts**, exactly what the dashboard pushes to your Bark, WeCom or other
  channels (your sources, keywords and alert language). Subscribe with the topic `my_alerts`.
- `op = "event"`: **topic events** such as `announcement.binance` or `news.*`, with structured
  `data` described by the event schema.

Tokenearly does not POST alerts to URLs you host. The custom "Webhook" notification channel
has been retired; read alerts over the API instead (stream, REST or MCP).

中文：消息格式以线上 `asyncapi.json`、`/v1/schema` 和[开发者文档](https://tokenearly.com/developers)为准，本仓库不再维护副本。Tokenearly 不会向你自建的网址推送消息，自填「Webhook」通知渠道已下线，请通过开发者 API 读取。

한국어: 메시지 형식은 온라인 `asyncapi.json`, `/v1/schema`, [개발자 문서](https://tokenearly.com/ko/developers)를 기준으로 하며 이 저장소는 사본을 유지하지 않습니다. Tokenearly는 사용자가 운영하는 URL로 알림을 보내지 않습니다. 사용자 지정 「Webhook」 알림 채널은 종료되었으니 개발자 API로 받아 주세요.
