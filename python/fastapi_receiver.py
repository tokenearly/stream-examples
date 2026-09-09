"""Receive Tokenearly webhook alerts and forward them to Discord, Slack, Feishu and/or DingTalk.

Run:
    pip install -r requirements.txt
    export TOKENEARLY_WEBHOOK_TOKEN=change-me            # same value as "Bearer Token" in the Tokenearly dashboard
    export DISCORD_WEBHOOK_URL=https://discord.com/api/webhooks/...
    export SLACK_WEBHOOK_URL=https://hooks.slack.com/services/...
    export FEISHU_WEBHOOK_URL=https://open.feishu.cn/open-apis/bot/v2/hook/...
    export FEISHU_SECRET=...                              # optional, only if the Feishu bot has "signature" enabled
    export DINGTALK_WEBHOOK_URL=https://oapi.dingtalk.com/robot/send?access_token=...
    export DINGTALK_SECRET=...                            # optional, only if the DingTalk bot uses "sign" security
    uvicorn fastapi_receiver:app --host 0.0.0.0 --port 8000

Then set https://<your host>/tokenearly as the Webhook URL in https://tokenearly.com/dashboard.

Payload reference: ../docs/payload.md
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import logging
import os
import time
import urllib.parse
from typing import Any, Optional

import httpx
from fastapi import BackgroundTasks, FastAPI, Header, HTTPException, Request

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("tokenearly-webhook")

app = FastAPI(title="Tokenearly webhook receiver")

TOKEN = os.environ.get("TOKENEARLY_WEBHOOK_TOKEN", "")
DISCORD_WEBHOOK_URL = os.environ.get("DISCORD_WEBHOOK_URL", "")
SLACK_WEBHOOK_URL = os.environ.get("SLACK_WEBHOOK_URL", "")
FEISHU_WEBHOOK_URL = os.environ.get("FEISHU_WEBHOOK_URL", "")
FEISHU_SECRET = os.environ.get("FEISHU_SECRET", "")
DINGTALK_WEBHOOK_URL = os.environ.get("DINGTALK_WEBHOOK_URL", "")
DINGTALK_SECRET = os.environ.get("DINGTALK_SECRET", "")

HTTP_TIMEOUT = 10.0


# ---------------------------------------------------------------------------
# Payload helpers
# ---------------------------------------------------------------------------
def parse_alert(body: dict[str, Any]) -> dict[str, Any]:
    """Normalise the Tokenearly body into title / content / url / timestamp / source / headline."""
    title = str(body.get("title", "")).strip()
    content = str(body.get("content", ""))
    url = str(body.get("url", "") or "")
    timestamp = int(body.get("timestamp") or time.time())
    source = title[1:-1] if title.startswith("【") and title.endswith("】") else ""
    first_line = content.split("\n", 1)[0].strip()
    for marker in ("[ZH] ", "[EN] "):
        if first_line.startswith(marker):
            first_line = first_line[len(marker):]
    return {
        "title": title,
        "content": content,
        "url": url,
        "timestamp": timestamp,
        "source": source,
        "headline": first_line or title,
    }


def plain_text(alert: dict[str, Any]) -> str:
    return f"{alert['title']}\n{alert['content']}" if alert["title"] else alert["content"]


# ---------------------------------------------------------------------------
# Forwarders (one function per destination)
# ---------------------------------------------------------------------------
async def forward_to_discord(client: httpx.AsyncClient, alert: dict[str, Any]) -> None:
    """Discord webhook: https://discord.com/developers/docs/resources/webhook#execute-webhook"""
    if not DISCORD_WEBHOOK_URL:
        return
    embed: dict[str, Any] = {
        "title": (alert["source"] or alert["title"] or "Tokenearly")[:256],
        "description": alert["content"][:4096],
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(alert["timestamp"])),
        "footer": {"text": "Tokenearly"},
    }
    if alert["url"]:
        embed["url"] = alert["url"]
    resp = await client.post(DISCORD_WEBHOOK_URL, json={"embeds": [embed]})
    resp.raise_for_status()


async def forward_to_slack(client: httpx.AsyncClient, alert: dict[str, Any]) -> None:
    """Slack incoming webhook: https://api.slack.com/messaging/webhooks"""
    if not SLACK_WEBHOOK_URL:
        return
    text = f"*{alert['title']}*\n{alert['content']}" if alert["title"] else alert["content"]
    resp = await client.post(SLACK_WEBHOOK_URL, json={"text": text})
    resp.raise_for_status()


def _feishu_sign(secret: str, timestamp: int) -> str:
    # Feishu custom bot signature: base64(HMAC-SHA256(key=f"{timestamp}\n{secret}", msg=""))
    string_to_sign = f"{timestamp}\n{secret}"
    digest = hmac.new(string_to_sign.encode("utf-8"), b"", digestmod=hashlib.sha256).digest()
    return base64.b64encode(digest).decode("utf-8")


async def forward_to_feishu(client: httpx.AsyncClient, alert: dict[str, Any]) -> None:
    """Feishu / Lark custom bot (text message)."""
    if not FEISHU_WEBHOOK_URL:
        return
    payload: dict[str, Any] = {"msg_type": "text", "content": {"text": plain_text(alert)}}
    if FEISHU_SECRET:
        ts = int(time.time())
        payload["timestamp"] = str(ts)
        payload["sign"] = _feishu_sign(FEISHU_SECRET, ts)
    resp = await client.post(FEISHU_WEBHOOK_URL, json=payload)
    resp.raise_for_status()
    data = resp.json()
    if data.get("code") not in (0, None):
        raise RuntimeError(f"Feishu error: {data}")


def _dingtalk_signed_url(url: str, secret: str) -> str:
    # DingTalk custom bot "sign" mode: HMAC-SHA256(secret, f"{timestamp_ms}\n{secret}") → base64 → urlencode
    ts = int(time.time() * 1000)
    string_to_sign = f"{ts}\n{secret}"
    digest = hmac.new(secret.encode("utf-8"), string_to_sign.encode("utf-8"), digestmod=hashlib.sha256).digest()
    sign = urllib.parse.quote_plus(base64.b64encode(digest).decode("utf-8"))
    joiner = "&" if "?" in url else "?"
    return f"{url}{joiner}timestamp={ts}&sign={sign}"


async def forward_to_dingtalk(client: httpx.AsyncClient, alert: dict[str, Any]) -> None:
    """DingTalk custom bot (text message). If your bot uses the "custom keyword" security setting,
    make sure the keyword appears in the message, e.g. add it to the title."""
    if not DINGTALK_WEBHOOK_URL:
        return
    url = _dingtalk_signed_url(DINGTALK_WEBHOOK_URL, DINGTALK_SECRET) if DINGTALK_SECRET else DINGTALK_WEBHOOK_URL
    resp = await client.post(url, json={"msgtype": "text", "text": {"content": plain_text(alert)}})
    resp.raise_for_status()
    data = resp.json()
    if data.get("errcode") not in (0, None):
        raise RuntimeError(f"DingTalk error: {data}")


FORWARDERS = (forward_to_discord, forward_to_slack, forward_to_feishu, forward_to_dingtalk)


async def fan_out(alert: dict[str, Any]) -> None:
    async with httpx.AsyncClient(timeout=HTTP_TIMEOUT) as client:
        for forwarder in FORWARDERS:
            try:
                await forwarder(client, alert)
            except Exception as exc:  # noqa: BLE001 - one failing destination must not block the others
                log.warning("%s failed: %s", forwarder.__name__, exc)


# ---------------------------------------------------------------------------
# Endpoint
# ---------------------------------------------------------------------------
def check_token(authorization: Optional[str]) -> None:
    if not TOKEN:
        return  # no token configured → accept everything (not recommended outside local testing)
    expected = f"Bearer {TOKEN}"
    if not authorization or not hmac.compare_digest(authorization.strip(), expected):
        raise HTTPException(status_code=401, detail="bad bearer token")


@app.post("/tokenearly")
async def receive(request: Request, background: BackgroundTasks,
                  authorization: Optional[str] = Header(default=None)) -> dict[str, Any]:
    check_token(authorization)
    try:
        body = await request.json()
    except ValueError:
        raise HTTPException(status_code=400, detail="body must be JSON")
    if not isinstance(body, dict):
        raise HTTPException(status_code=400, detail="body must be a JSON object")

    alert = parse_alert(body)
    log.info("alert from %s: %s", alert["source"] or "-", alert["headline"][:120])
    # Respond within Tokenearly's 10 s window; forward in the background.
    background.add_task(fan_out, alert)
    return {"ok": True}


@app.get("/healthz")
async def healthz() -> dict[str, str]:
    return {"status": "ok"}
