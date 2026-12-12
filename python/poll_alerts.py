"""No long-lived connection needed? Poll your alerts over REST and forward new ones.

    pip install -r requirements.txt
    export TOKENEARLY_API_KEY=te_live_...
    export SLACK_WEBHOOK_URL=https://hooks.slack.com/services/...   # any of the four, see ../.env.example
    python poll_alerts.py

Calls GET https://api.tokenearly.com/v1/alerts?after=<last alert id> every POLL_SECONDS (default 10).
REST allows one request per interval per key and the server keeps 7 days of alerts, so a
stopped poller catches up on restart. For instant delivery use stream_forward.py instead.
"""
from __future__ import annotations

import asyncio
import logging
import os
import sys

import httpx

from api import FatalError, alerts_after, api_key, auth_headers, newest_alert_id
from checkpoint import Checkpoint
from destinations import Destinations, format_alert

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("tokenearly.poll")

POLL_SECONDS = float(os.environ.get("POLL_SECONDS", "10"))


async def run() -> None:
    state = Checkpoint()
    dest = Destinations()
    async with httpx.AsyncClient(headers=auth_headers(api_key()), timeout=10) as http:
        try:
            if not state.last_alert_id:
                # First run: start from now instead of forwarding the last 7 days.
                state.last_alert_id = await newest_alert_id(http) or ""
                state.save()
                log.info("starting after alert %s", state.last_alert_id or "(none yet)")
            while True:
                if not state.last_alert_id:
                    state.last_alert_id = await newest_alert_id(http) or ""
                else:
                    async for alert in alerts_after(http, state.last_alert_id):
                        await dest.send(format_alert(alert))
                        state.last_alert_id = alert["id"]
                        state.save()
                await asyncio.sleep(POLL_SECONDS)
        finally:
            await dest.close()


def main() -> None:
    try:
        asyncio.run(run())
    except FatalError as exc:
        log.error("%s", exc)
        sys.exit(1)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
