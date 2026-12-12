"""Where to resume after a restart: the last stream cursor / event id and the last alert id.

Kept in a small JSON file (STATE_FILE, default tokenearly_state.json) and written after each
forwarded message, so a restart neither repeats nor skips anything within the replay window.
"""
from __future__ import annotations

import json
import os
from collections import OrderedDict
from typing import Optional


class Checkpoint:
    def __init__(self, path: Optional[str] = None) -> None:
        self.path = path or os.environ.get("STATE_FILE", "tokenearly_state.json")
        data = {}
        if os.path.exists(self.path):
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)  # a corrupt file is an error: fix or delete it, do not guess
        self.ws_cursor: str = data.get("ws_cursor", "")        # last resume_cursor from an event frame
        self.last_event_id: str = data.get("last_event_id", "")  # greatest processed event id
        self.last_alert_id: str = data.get("last_alert_id", "")  # newest forwarded my-alert id

    def resume_after(self) -> str:
        return self.ws_cursor or self.last_event_id

    def save(self) -> None:
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"ws_cursor": self.ws_cursor, "last_event_id": self.last_event_id,
                       "last_alert_id": self.last_alert_id}, f)
        os.replace(tmp, self.path)


class Seen:
    """Bounded set of ids already forwarded (replays and REST catch-up can overlap the live stream)."""

    def __init__(self, size: int = 5000) -> None:
        self.size, self.ids = size, OrderedDict()

    def add(self, key: str) -> bool:
        """True the first time a key is seen."""
        if key in self.ids:
            return False
        self.ids[key] = None
        if len(self.ids) > self.size:
            self.ids.popitem(last=False)
        return True
