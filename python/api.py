"""Minimal REST client for the parts these examples use: GET /v1/alerts.

Reference: https://api.tokenearly.com/v1/openapi.json · docs: https://tokenearly.com/en/developers
"""
from __future__ import annotations

import asyncio
import logging
import os
from typing import Any, AsyncIterator, Optional

import httpx

log = logging.getLogger("tokenearly.api")

API_URL = os.environ.get("TOKENEARLY_API_URL", "https://api.tokenearly.com/v1")
STREAM_URL = os.environ.get("TOKENEARLY_STREAM_URL", "wss://api.tokenearly.com/v1/stream")


class FatalError(Exception):
    """Credentials, permissions or a parameter are wrong: retrying unchanged cannot help."""


def api_key() -> str:
    key = os.environ.get("TOKENEARLY_API_KEY", "").strip()
    if not key:
        raise FatalError("TOKENEARLY_API_KEY is not set. Create a key in the Tokenearly dashboard "
                         "(Developer API) and export it, e.g. export TOKENEARLY_API_KEY=te_live_...")
    return key


def auth_headers(key: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {key}"}


def _error(resp: httpx.Response) -> str:
    try:
        err = resp.json()["error"]
        return f"{err['code']}: {err['message']}"
    except Exception:
        return resp.text[:200]


async def get_json(client: httpx.AsyncClient, path: str, params: dict[str, Any]) -> tuple[dict, int]:
    """GET with the REST rate limit honoured. Returns (body, seconds to wait before the next request)."""
    delay = 1
    while True:
        try:
            resp = await client.get(API_URL + path, params=params)
        except httpx.HTTPError as exc:
            log.warning("GET %s failed (%s), retrying in %ss", path, type(exc).__name__, delay)
        else:
            if resp.status_code == 429:
                wait = int(resp.headers.get("Retry-After", "1"))
                log.info("rate limited, waiting %ss", wait)
                await asyncio.sleep(wait)
                continue
            if resp.status_code in (401, 403, 400):
                raise FatalError(f"GET {path} → HTTP {resp.status_code} {_error(resp)}")
            if resp.status_code < 500:
                resp.raise_for_status()
                return resp.json(), int(resp.headers.get("X-RateLimit-Reset", "0"))
            log.warning("GET %s → HTTP %s, retrying in %ss", path, resp.status_code, delay)
        await asyncio.sleep(delay)
        delay = min(delay * 2, 60)


async def alerts_after(client: httpx.AsyncClient, after: str) -> AsyncIterator[dict]:
    """My alerts newer than `after` (an alert id), oldest first. The server keeps the last 7 days."""
    params: dict[str, Any] = {"after": after, "limit": 200}
    while True:
        page, wait = await get_json(client, "/alerts", params)
        if not page["channel_enabled"]:
            log.warning("the \"Developer API\" switch is off in the dashboard, so no new alerts are produced")
        for alert in page["alerts"]:
            yield alert
        if not page["has_more"]:
            return
        params[page["cursor_param"]] = page["next_cursor"]
        await asyncio.sleep(wait)


async def newest_alert_id(client: httpx.AsyncClient) -> Optional[str]:
    page, _ = await get_json(client, "/alerts", {"limit": 1})
    if not page["channel_enabled"]:
        log.warning("the \"Developer API\" switch is off in the dashboard, so no new alerts are produced")
    return page["alerts"][0]["id"] if page["alerts"] else None
