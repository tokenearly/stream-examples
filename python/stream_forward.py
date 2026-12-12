"""Read the Tokenearly real-time stream and forward each message to Discord, Slack, Feishu and/or DingTalk.

Your program opens the connection: Tokenearly does not call any URL of yours.

    pip install -r requirements.txt
    export TOKENEARLY_API_KEY=te_live_...          # dashboard → Developer API
    export DISCORD_WEBHOOK_URL=https://discord.com/api/webhooks/...   # any of the four, see ../.env.example
    python stream_forward.py

TOKENEARLY_TOPICS (default: my_alerts) chooses what to receive:
  my_alerts            the alerts the dashboard already sends you (your sources, keywords, language);
                       turn on the "Developer API" switch under notification channels first
  announcement.*,...   topic events, e.g. announcement.binance,news.*,twitter.44196397

Protocol (messages, close codes, heartbeat) is defined by https://api.tokenearly.com/v1/asyncapi.json
and documented at https://tokenearly.com/en/developers/websocket.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import sys
from urllib.parse import urlencode

import httpx
import websockets
from websockets.exceptions import ConnectionClosed, InvalidStatus

from api import STREAM_URL, FatalError, alerts_after, api_key, auth_headers
from checkpoint import Checkpoint, Seen
from destinations import Destinations, format_alert, format_event

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("tokenearly.stream")

TOPICS = os.environ.get("TOKENEARLY_TOPICS", "my_alerts")

# Close codes after which reconnecting unchanged cannot succeed (see the asyncapi.json description).
FATAL_CLOSE = {
    4001: "API key missing, invalid, reset, revoked or expired",
    4003: "account not allowed (plan, registration, disabled account or IP allowlist)",
    4400: "bad `after` cursor: delete the state file to start live",
}


class Forwarder:
    def __init__(self) -> None:
        self.key = api_key()
        self.state = Checkpoint()
        self.seen_events, self.seen_alerts = Seen(), Seen()
        self.dest = Destinations()
        self.http = httpx.AsyncClient(headers=auth_headers(self.key), timeout=10)
        self.delay = 1  # reconnect backoff: 1, 2, 4 … 60 seconds, reset after a successful welcome

    def url(self) -> str:
        params = {"topics": TOPICS}
        if self.state.resume_after():
            params["after"] = self.state.resume_after()
        return f"{STREAM_URL}?{urlencode(params)}"

    async def on_alert(self, alert: dict) -> None:
        if self.seen_alerts.add(alert["id"]):
            await self.dest.send(format_alert(alert))
        if alert["id"] > self.state.last_alert_id:  # ids are hex ObjectIds: string order = time order
            self.state.last_alert_id = alert["id"]
            self.state.save()

    async def on_event(self, frame: dict) -> None:
        event = frame["event"]
        data = event.get("data") or {}
        # Forward each event once. A post can first arrive shortened (complete = false);
        # its complete version follows as a new revision, so wait for that one.
        if not (event["type"] == "twitter" and data.get("complete") is False):
            if self.seen_events.add(event["id"]):
                await self.dest.send(format_event(event))
        self.state.ws_cursor = frame.get("resume_cursor", "")
        self.state.last_event_id = max(self.state.last_event_id, event["id"])
        self.state.save()

    async def catch_up_alerts(self) -> None:
        """The stream does not replay my alerts: fetch the ones sent while we were offline."""
        if not self.state.last_alert_id:
            return
        n = 0
        async for alert in alerts_after(self.http, self.state.last_alert_id):
            await self.on_alert(alert)
            n += 1
        log.info("caught up %d alert(s) over REST", n)

    async def session(self) -> bool:
        """One connection. Returns True when the server ended a replay batch and wants a reconnect."""
        async with websockets.connect(self.url(), additional_headers=auth_headers(self.key),
                                      max_size=16 << 20) as ws:
            timeout = None  # until welcome tells us the heartbeat interval
            while True:
                raw = await asyncio.wait_for(ws.recv(), timeout)  # silence for 2 heartbeats = dead link
                msg = json.loads(raw)
                op = msg["op"]
                if op == "welcome":
                    timeout = 2 * msg["heartbeat_seconds"]
                    self.delay = 1
                    my = msg.get("my_alerts") or {}
                    log.info("connected: topics=%s denied=%s unknown=%s my_alerts=%s",
                             msg.get("topics"), msg.get("denied"), msg.get("unknown"), my)
                    if my.get("subscribed") and not my.get("channel_enabled"):
                        log.warning("turn on the \"Developer API\" switch under notification channels "
                                    "in the dashboard, otherwise no alerts are produced")
                    if my.get("subscribed"):
                        await self.catch_up_alerts()
                elif op == "alert":
                    await self.on_alert(msg["alert"])
                elif op == "event":
                    await self.on_event(msg)
                elif op == "replay_done":
                    log.info("replayed %d event(s)%s", msg["count"], ", more to fetch" if msg["truncated"] else "")
                    if msg["truncated"]:
                        return True
                elif op == "notice":
                    log.info("notice: %s", msg["notice"]["title"].get("en"))
                elif op == "error":
                    log.error("server error %s: %s", msg["code"], msg["message"])
                # ping / pong / subscribed need no action

    async def run(self) -> None:
        try:
            while True:
                try:
                    if await self.session():
                        continue  # next replay batch right away
                except ConnectionClosed as exc:
                    code = exc.rcvd.code if exc.rcvd else None
                    if code in FATAL_CLOSE:
                        raise FatalError(f"stream closed with {code}: {FATAL_CLOSE[code]}. Not reconnecting.")
                    if code == 4029:  # this key's connection allowance is in use (1 connection per key)
                        log.warning("4029: another connection is using this key; retrying in %ss", max(self.delay, 5))
                        self.delay = max(self.delay, 5)
                    else:
                        log.warning("disconnected (close code %s), reconnecting in %ss", code, self.delay)
                except InvalidStatus as exc:
                    if exc.response.status_code < 500:
                        raise FatalError(f"handshake rejected: HTTP {exc.response.status_code}")
                    log.warning("handshake failed: HTTP %s, retrying in %ss", exc.response.status_code, self.delay)
                except (OSError, asyncio.TimeoutError) as exc:
                    log.warning("connection lost (%s), reconnecting in %ss", type(exc).__name__, self.delay)
                await asyncio.sleep(self.delay)
                self.delay = min(self.delay * 2, 60)
        finally:
            await self.http.aclose()
            await self.dest.close()


def main() -> None:
    try:
        asyncio.run(Forwarder().run())
    except FatalError as exc:
        log.error("%s", exc)
        sys.exit(1)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
