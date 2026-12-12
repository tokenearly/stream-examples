"""Turn Tokenearly stream messages into chat text and post it to Discord, Slack, Feishu and DingTalk.

The URLs configured here are the *incoming webhooks of your own chat groups* (Discord channel
webhook, Slack incoming webhook, Feishu / DingTalk group bot). They are where this forwarder
sends messages to. Tokenearly never calls them: your program reads Tokenearly over the API and
forwards what it receives.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import os
import time
import urllib.parse
from typing import Any, Optional

import httpx

log = logging.getLogger("tokenearly.forward")
# httpx logs every request URL at INFO; chat webhook URLs are secrets, so keep them out of the log.
logging.getLogger("httpx").setLevel(logging.WARNING)

HTTP_TIMEOUT = 10.0
LANG = os.environ.get("TOKENEARLY_LANG", "en")  # title language for topic events: zh / en / ko


# ---------------------------------------------------------------------------
# Formatting: one message = {"title", "text", "url"}
# ---------------------------------------------------------------------------
def format_alert(alert: dict[str, Any]) -> dict[str, str]:
    """op = "alert" (my alerts): the same text your Bark or WeCom channel receives."""
    return {
        "title": alert.get("title") or "Tokenearly",
        "text": alert.get("text") or "",
        "url": alert.get("url") or "",
    }


def _pick(texts: Optional[dict[str, str]]) -> str:
    texts = texts or {}
    return texts.get(LANG) or next((v for v in texts.values() if v), "")


def format_event(event: dict[str, Any]) -> dict[str, str]:
    """op = "event" (topic events). Field reference: https://api.tokenearly.com/v1/schema"""
    data = event.get("data") or {}
    source = (event.get("source") or {}).get("name") or event.get("topic", "")
    kind = event.get("type")
    if kind == "twitter":
        author = data.get("author") or {}
        title = f"@{author.get('screen_name') or source} · {data.get('kind', '')}"
        text = data.get("text") or ""
        change = data.get("change")
        if change:
            text = f"{change.get('field')}: {change.get('old')} → {change.get('new')}"
    elif kind == "signal":
        title = f"[{source}] {_pick(data.get('titles'))}"
        text = _pick(data.get("contents"))
    else:  # announcement / news
        title = f"[{source}]"
        text = _pick(data.get("titles"))
        if kind == "news" and data.get("summary"):
            text = f"{text}\n{data['summary']}"
    url = data.get("url") or ""
    if url and url not in text:
        text = f"{text}\n{url}"
    return {"title": title, "text": text, "url": url}


# ---------------------------------------------------------------------------
# Destinations (one small function each)
# ---------------------------------------------------------------------------
async def to_discord(client: httpx.AsyncClient, url: str, msg: dict[str, str]) -> None:
    """Discord channel webhook: https://discord.com/developers/docs/resources/webhook#execute-webhook"""
    embed: dict[str, Any] = {
        "title": msg["title"][:256],
        "description": msg["text"][:4096],
        "footer": {"text": "Tokenearly"},
    }
    if msg["url"]:
        embed["url"] = msg["url"]
    resp = await client.post(url, json={"embeds": [embed]})
    resp.raise_for_status()


async def to_slack(client: httpx.AsyncClient, url: str, msg: dict[str, str]) -> None:
    """Slack incoming webhook: https://api.slack.com/messaging/webhooks"""
    resp = await client.post(url, json={"text": f"*{msg['title']}*\n{msg['text']}"})
    resp.raise_for_status()


def _feishu_sign(secret: str, timestamp: int) -> str:
    # Feishu custom bot signature: base64(HMAC-SHA256(key=f"{timestamp}\n{secret}", msg=""))
    digest = hmac.new(f"{timestamp}\n{secret}".encode(), b"", hashlib.sha256).digest()
    return base64.b64encode(digest).decode()


async def to_feishu(client: httpx.AsyncClient, url: str, msg: dict[str, str]) -> None:
    """Feishu / Lark group bot, text message. Set FEISHU_SECRET if the bot has signature verification on."""
    payload: dict[str, Any] = {"msg_type": "text", "content": {"text": f"{msg['title']}\n{msg['text']}"}}
    secret = os.environ.get("FEISHU_SECRET")
    if secret:
        ts = int(time.time())
        payload.update(timestamp=str(ts), sign=_feishu_sign(secret, ts))
    resp = await client.post(url, json=payload)
    resp.raise_for_status()
    body = resp.json()
    if body.get("code") not in (0, None):
        raise RuntimeError(f"Feishu rejected the message: {json.dumps(body, ensure_ascii=False)}")


def _dingtalk_signed(url: str, secret: str) -> str:
    # DingTalk "sign" security: base64(HMAC-SHA256(secret, f"{timestamp_ms}\n{secret}")), URL-encoded
    ts = int(time.time() * 1000)
    digest = hmac.new(secret.encode(), f"{ts}\n{secret}".encode(), hashlib.sha256).digest()
    sign = urllib.parse.quote_plus(base64.b64encode(digest).decode())
    return f"{url}{'&' if '?' in url else '?'}timestamp={ts}&sign={sign}"


async def to_dingtalk(client: httpx.AsyncClient, url: str, msg: dict[str, str]) -> None:
    """DingTalk group bot, text message. With the "custom keyword" security setting the keyword
    must appear in the message; with "sign" set DINGTALK_SECRET."""
    secret = os.environ.get("DINGTALK_SECRET")
    target = _dingtalk_signed(url, secret) if secret else url
    resp = await client.post(target, json={"msgtype": "text", "text": {"content": f"{msg['title']}\n{msg['text']}"}})
    resp.raise_for_status()
    body = resp.json()
    if body.get("errcode") not in (0, None):
        raise RuntimeError(f"DingTalk rejected the message: {json.dumps(body, ensure_ascii=False)}")


SENDERS = {
    "DISCORD_WEBHOOK_URL": to_discord,
    "SLACK_WEBHOOK_URL": to_slack,
    "FEISHU_WEBHOOK_URL": to_feishu,
    "DINGTALK_WEBHOOK_URL": to_dingtalk,
}


class Destinations:
    """Posts each message to every chat webhook configured in the environment."""

    def __init__(self) -> None:
        self.targets = [(name, fn, os.environ[name]) for name, fn in SENDERS.items() if os.environ.get(name)]
        self.client = httpx.AsyncClient(timeout=HTTP_TIMEOUT)
        if self.targets:
            log.info("forwarding to: %s", ", ".join(name for name, _, _ in self.targets))
        else:
            log.warning("no chat webhook configured (see .env.example): messages are only printed here")

    async def send(self, msg: dict[str, str]) -> None:
        if not self.targets:
            print(f"{msg['title']}\n{msg['text']}\n", flush=True)
            return
        for name, fn, url in self.targets:
            try:
                await fn(self.client, url, msg)
            except httpx.HTTPStatusError as exc:  # keep the webhook URL (it is a secret) out of the log
                log.error("forward to %s failed: HTTP %s %s", name, exc.response.status_code, exc.response.text[:200])
            except Exception as exc:  # one failing chat must not stop the others; the failure is logged
                log.error("forward to %s failed: %s", name, type(exc).__name__ if isinstance(exc, httpx.HTTPError) else exc)

    async def close(self) -> None:
        await self.client.aclose()
