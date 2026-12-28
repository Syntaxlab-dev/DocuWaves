"""Maintenance mode: everything can be read, nothing can be changed.

For moving to another server, restoring a backup or a release day on which
nobody should publish. An administrator switches it on under Diagnostics.
While it is on

- every change through the admin API, the REST API, the MCP endpoint and
  docs-as-code is refused with 503 and the reason (auth_guard.py);
- the background jobs that write content -- scheduled publishing, expiring
  pages, pulling the remote -- wait, and catch up afterwards (main.py).

Readers notice nothing: their votes and searches are still counted, since
those are not content. Signing in and out keeps working, because the person
who has to switch it off again must be able to.

Kept in the database rather than in _site.yml: writing it there would be a
change to the very content that is to hold still.
"""
import json
from datetime import datetime, timezone

from app.services import db

NOTE_MAX = 200
_NAME = "maintenance"


def _placeholder() -> str:
    return "%s" if db.is_postgres() else "?"


def status() -> dict:
    with db.get_connection() as conn:
        row = conn.execute(f"SELECT value FROM instance_state WHERE name = {_placeholder()}", (_NAME,)).fetchone()
    value = json.loads(row[0]) if row else {}
    return {
        "on": bool(value.get("on")),
        "note": value.get("note", ""),
        "by": value.get("by", ""),
        "since": value.get("since", ""),
    }


def is_on() -> bool:
    return status()["on"]


def switch(on: bool, note: str = "", by: str = "") -> dict:
    p = _placeholder()
    value = {"on": True, "note": " ".join(note.split())[:NOTE_MAX], "by": by,
             "since": datetime.now(timezone.utc).isoformat(timespec="seconds")} if on else {}
    with db.get_connection() as conn:
        conn.execute(
            f"INSERT INTO instance_state (name, value) VALUES ({p}, {p}) "
            "ON CONFLICT (name) DO UPDATE SET value = excluded.value",
            (_NAME, json.dumps(value)),
        )
    return status()


def message() -> str:
    """What a refused caller is told."""
    note = status()["note"]
    return "Maintenance: nothing can be changed at the moment." + (f" {note}" if note else "")
