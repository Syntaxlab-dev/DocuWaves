"""Server-side overlay on top of Starlette's stateless signed-cookie
session -- lets a login be revoked (logout) even though the cookie's own
signature stays valid until it expires. Same pattern as CachePanel's own
session_registry_store.py."""

import hashlib
import threading
import time
from datetime import datetime, timedelta, timezone

from app.services import db


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def create(session_id: str, username: str, client_ip: str, user_agent: str) -> None:
    placeholder = "%s" if db.is_postgres() else "?"
    now = _now_iso()
    with db.get_connection() as conn:
        conn.execute(
            f"INSERT INTO sessions (session_id, username, created_at, last_seen_at, client_ip, user_agent) "
            f"VALUES ({placeholder}, {placeholder}, {placeholder}, {placeholder}, {placeholder}, {placeholder})",
            (session_id, username, now, now, client_ip, user_agent),
        )


def exists(session_id: str) -> bool:
    placeholder = "%s" if db.is_postgres() else "?"
    with db.get_connection() as conn:
        row = conn.execute(f"SELECT 1 FROM sessions WHERE session_id = {placeholder}", (session_id,)).fetchone()
    return row is not None


# last_seen_at is shown as "last active", to the minute at best. Writing it
# on EVERY admin request turned each page load of the admin UI into a
# database write, serialised against every reindex; once a minute is plenty.
_TOUCH_INTERVAL_SECONDS = 60
_last_touch: dict[str, float] = {}
_touch_lock = threading.Lock()


def touch(session_id: str) -> None:
    now = time.monotonic()
    with _touch_lock:
        if now - _last_touch.get(session_id, float("-inf")) < _TOUCH_INTERVAL_SECONDS:
            return
        if len(_last_touch) > 4096:
            _last_touch.clear()
        _last_touch[session_id] = now
    placeholder = "%s" if db.is_postgres() else "?"
    with db.get_connection() as conn:
        conn.execute(
            f"UPDATE sessions SET last_seen_at = {placeholder} WHERE session_id = {placeholder}",
            (_now_iso(), session_id),
        )


def revoke_for_user(username: str) -> int:
    """Signs one account out everywhere, and says how many sessions that
    was.

    Called when an account is DELETED and when its role is lowered. The
    middleware already re-reads the role on every request, so this is not
    what makes the change take effect -- it is what makes it visible: the
    person is returned to the login screen instead of clicking around an
    admin UI whose every button has quietly started answering 403."""
    placeholder = "%s" if db.is_postgres() else "?"
    with db.get_connection() as conn:
        cursor = conn.execute(f"DELETE FROM sessions WHERE username = {placeholder}", (username,))
        return cursor.rowcount if cursor.rowcount and cursor.rowcount > 0 else 0


def sessions_for(username: str) -> list[dict]:
    """One account's live sessions, newest first -- what the account list
    shows as "signed in on 2 devices", so an admin removing somebody can see
    that it took."""
    placeholder = "%s" if db.is_postgres() else "?"
    with db.get_connection() as conn:
        rows = conn.execute(
            f"SELECT created_at, last_seen_at FROM sessions WHERE username = {placeholder} "
            f"ORDER BY last_seen_at DESC",
            (username,),
        ).fetchall()
    return [{"created_at": row[0], "last_seen_at": row[1]} for row in rows]


def _handle(session_id: str) -> str:
    """What a session is called outside this module. Its id is half of what
    signs somebody in (the cookie's signature is the other), so the id itself
    is never sent anywhere."""
    return hashlib.sha256(session_id.encode()).hexdigest()[:16]


def own_sessions(username: str, current: str) -> list[dict]:
    """One account's sessions for that account's own eyes: with address and
    browser, so a device can be told from another."""
    placeholder = "%s" if db.is_postgres() else "?"
    with db.get_connection() as conn:
        rows = conn.execute(
            "SELECT session_id, created_at, last_seen_at, client_ip, user_agent FROM sessions "
            f"WHERE username = {placeholder} ORDER BY last_seen_at DESC",
            (username,),
        ).fetchall()
    return [
        {
            "id": _handle(row[0]), "created_at": row[1], "last_seen_at": row[2],
            "address": row[3], "user_agent": row[4][:300], "current": row[0] == current,
        }
        for row in rows
    ]


def revoke_own(username: str, handle: str) -> bool:
    placeholder = "%s" if db.is_postgres() else "?"
    with db.get_connection() as conn:
        rows = conn.execute(f"SELECT session_id FROM sessions WHERE username = {placeholder}", (username,)).fetchall()
    session_id = next((row[0] for row in rows if _handle(row[0]) == handle), None)
    if session_id is None:
        return False
    revoke(session_id)
    return True


def count() -> int:
    with db.get_connection() as conn:
        return int(conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0])


def revoke(session_id: str) -> None:
    placeholder = "%s" if db.is_postgres() else "?"
    with db.get_connection() as conn:
        conn.execute(f"DELETE FROM sessions WHERE session_id = {placeholder}", (session_id,))


def revoke_others(username: str, keep_session_id: str) -> int:
    """Signs one account out everywhere EXCEPT the session making the call --
    what a password change does, so a password changed because it leaked also
    ends whatever session the leak was used to open."""
    placeholder = "%s" if db.is_postgres() else "?"
    with db.get_connection() as conn:
        cursor = conn.execute(
            f"DELETE FROM sessions WHERE username = {placeholder} AND session_id <> {placeholder}",
            (username, keep_session_id or ""),
        )
        return cursor.rowcount if cursor.rowcount and cursor.rowcount > 0 else 0


# The session cookie lives 30 days (main.py); a row not seen for longer than
# that can never be used again and only makes "signed in on N devices" wrong.
STALE_AFTER_DAYS = 30


def prune_stale() -> int:
    cutoff = (datetime.now(timezone.utc) - timedelta(days=STALE_AFTER_DAYS)).isoformat()
    placeholder = "%s" if db.is_postgres() else "?"
    with db.get_connection() as conn:
        cursor = conn.execute(f"DELETE FROM sessions WHERE last_seen_at < {placeholder}", (cutoff,))
        return cursor.rowcount if cursor.rowcount and cursor.rowcount > 0 else 0
