# Tokenearly Webhook payload

Last updated: 2026-12-12

When you add a **Webhook** channel in the Tokenearly dashboard (https://tokenearly.com/dashboard → notification channels → Webhook), Tokenearly sends every matched alert to your URL as one HTTP `POST` with a small JSON body of four fields: `title`, `content`, `timestamp` and `url`. The body is the same for every alert type (exchange announcement, news, X post, signal, price alert); the alert type is recognisable from the `title`. This page documents the request exactly as the Tokenearly push service sends it.

## Request

```
POST <your webhook URL>
Content-Type: application/json
Authorization: Bearer <token>        # only when you set a Bearer Token for the channel
User-Agent: (aiohttp default)
```

| Header | When | Notes |
|---|---|---|
| `Content-Type: application/json` | always | Body is UTF-8 JSON |
| `Authorization: Bearer <token>` | only if you filled in *Bearer Token* in the dashboard | Compare it with a constant-time comparison and reject everything else |

Tokenearly waits **10 seconds** for a response and treats HTTP **200, 201 or 204** as delivered. Any other status or a timeout is a failure; each alert is attempted up to **3 times** (network errors and timeouts wait 1 s and then 2 s between attempts; non-2xx responses are retried immediately). Respond fast and do your own forwarding asynchronously.

## Body

| Field | Type | Always present | Description |
|---|---|---|---|
| `title` | string | yes | Short headline. Exchange announcements use `【<name>】` — Chinese name plus English name for exchanges that have one (`【币安(Binance)】`, `【欧易(OKX)】`, `【火币(HTX)】`, `【抹茶(MEXC)】`, `【库币(KuCoin)】`) and the plain name otherwise (`【Bitget】`, `【Bybit】`, `【Gate.io】`, `【Upbit】`, `【Bithumb】`). News uses the source name (`【Odaily】`, `【金色财经】`, `【BlockBeats】`, `【Foresight News】`, `【PANews】`, `【CoinMarketCap】`, `【华尔街见闻】`, `【The Block】`). Price alerts use `Price Alert - <symbol> <Above|Below|Crossed>` (Chinese: `合约价格提醒 - <symbol> <突破|跌破|穿越>`, Korean: `가격 알림 - …`). X posts use `🐦 <account> <post type>`. Signals use the signal's own title. |
| `content` | string | yes | Plain-text body, multi-line. Never truncated for Webhook. Blocks are separated by the line `— — — — — — — — — —` (see structure below). |
| `timestamp` | integer | yes | Unix time in **seconds** when Tokenearly sent the request (not when the exchange published the item). |
| `url` | string | yes for pushed alerts | Link to the original announcement, news item or post. Empty string `""` for price alerts and signals without a link. The dashboard *test* button sends a body without `url`. |

There are no other fields. Treat unknown fields as ignorable so future additions do not break your receiver.

### `content` structure

Announcements and news are rendered in the language you chose in the dashboard (`zh`, `en`, `ko`, or bilingual zh+en):

```
<title line>                       bilingual users get two lines: "[ZH] …" and "[EN] …"
— — — — — — — — — —
<summary>                          news only, when the source provides one
— — — — — — — — — —
📌 Related Tokens                  only when tokens were recognised; "📌 相关币种" (zh) / "📌 관련 토큰" (ko)
<SYMBOL> — <name> | #<rank> | $<price>
Listed: <exchange, exchange, …>    "上架:" (zh) / "상장:" (ko)
— — — — — — — — — —
<url>
— — — — — — — — — —
YYYY-MM-DD HH:MM:SS (UTC+8)        publication time of the item
— — — — — — — — — —
⏱ Free tier · delayed delivery     free-tier accounts only; "⏱ 免费版消息 · 延迟推送" (zh) / "⏱ 무료 버전 · 지연 전송" (ko)
```

Blocks that would be empty are omitted, so do not rely on a fixed number of separators. Practical parsing rules:

- First line of `content` = headline (strip a leading `[ZH] ` / `[EN] ` marker if present).
- `url` field = canonical link; use it for de-duplication.
- Source = text inside `【…】` in `title`.
- Time = last line matching `\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2} \(UTC\+8\)`.

Price alerts use a fixed 5–6 line body:

```
<symbol> Perpetual | <exchange>
Current: <price> USDT
Target: <price> USDT
Trigger: <Above|Below|Crossed> target price
Time: YYYY-MM-DD HH:MM:SS
Note: <your note>                  only if you set one
```

## Examples

Exchange announcement (English-language account; sample values, not a real listing):

```json
{
  "title": "【币安(Binance)】",
  "content": "Binance Will List Example Token (EXM) With Seed Tag Applied\n— — — — — — — — — —\n📌 Related Tokens\nEXM — Example Token | #512 | $0.0842\nListed: Binance, OKX, Bybit\n— — — — — — — — — —\nhttps://www.binance.com/en/support/announcement/detail/00000000000000000000000000000000\n— — — — — — — — — —\n2026-09-07 18:00:00 (UTC+8)",
  "timestamp": 1788775210,
  "url": "https://www.binance.com/en/support/announcement/detail/00000000000000000000000000000000"
}
```

News item (bilingual zh+en account, free tier):

```json
{
  "title": "【Odaily】",
  "content": "[ZH] 某交易所宣布上线 EXM 现货交易对\n[EN] An exchange announces EXM spot trading pair\n— — — — — — — — — —\nOdaily reports that the EXM/USDT spot pair opens at 10:00 UTC on 8 September; deposits are already open.\n— — — — — — — — — —\nhttps://www.odaily.news/newsflash/000000\n— — — — — — — — — —\n2026-09-07 18:05:00 (UTC+8)\n— — — — — — — — — —\n⏱ Free tier · delayed delivery",
  "timestamp": 1788775512,
  "url": "https://www.odaily.news/newsflash/000000"
}
```

Price alert (no link, so `url` is an empty string):

```json
{
  "title": "Price Alert - BTC/USDT Above",
  "content": "BTC/USDT Perpetual | Binance\nCurrent: 70120.5 USDT\nTarget: 70000 USDT\nTrigger: Above target price\nTime: 2026-09-07 18:10:00\nNote: breakout watch",
  "timestamp": 1788775803,
  "url": ""
}
```

Dashboard *test* button (no `url` field):

```json
{
  "title": "Tokenearly test notification",
  "content": "If you can read this, your Webhook channel works.",
  "timestamp": 1788775200
}
```

The exact wording of the test message depends on your dashboard language.

## Responding

Return `200` (or `201` / `204`) with any body within 10 seconds. Returning `401` for a wrong Bearer Token is fine: Tokenearly will retry twice more and then drop the alert, which is what you want for an unauthorised sender.

## FAQ

**Is the payload signed?** No. Authentication is the optional `Authorization: Bearer <token>` header. Use a long random token and HTTPS.

**Can I get JSON fields per exchange / coin instead of text?** Not today. Parse `title` (`【…】`) and the first line of `content`, and use `url` as the stable identifier.

**What timezone is the time inside `content`?** Always UTC+8, and it is labelled `(UTC+8)`. The `timestamp` field is Unix seconds (UTC).

**Which plans include Webhook?** Webhook is a paid-plan channel; see https://tokenearly.com/dashboard for current plan details.

---

Tokenearly is a real-time crypto alert platform for exchange token listings, announcements, news and X (Twitter) activity. It monitors 10+ crypto exchanges (Binance, OKX, Bybit, Bitget, MEXC, Gate.io, HTX, KuCoin, Upbit, Bithumb and more) and 8 crypto news sources (Binance and Gate.io over the exchanges' official WebSocket streams, with no polling interval to wait out), tracks chosen X accounts at sub-second latency (as fast as 50 ms from post to detection) for posts, replies, reposts, avatar and bio changes, filters by keywords, and pushes alerts to Telegram, Bark, PushDeer, WeCom, DingTalk and Feishu in Chinese, English and Korean, with a developer API for programmatic access.
