"""One password for one private project: for a customer who should read the
documentation without getting an account.

The project stays private (services/visibility.py): nothing lists it,
searches it or feeds it to anybody. What a password adds is a second way in,
at the project's own address. That address then says "password needed"
instead of "not found" -- it gives away that something is there, which is
what an address handed to a customer is for.

WHERE IT IS KEPT. As a bcrypt hash in the database. `_project.yml` would be
the wrong place even for the hash: the content repository is made to be
cloned.

WHO IS IN. The reader's signed session cookie remembers the projects it
opened, each with a fingerprint of the password's hash, so changing or
removing the password closes every door it opened.
"""
import hashlib
from datetime import datetime, timezone

import bcrypt
from starlette.requests import Request

from app.services import db, users_store

MIN_LENGTH = 6
_SESSION_KEY = "opened"


def _placeholder() -> str:
    return "%s" if db.is_postgres() else "?"


def _hash_of(project_slug: str) -> str:
    with db.get_connection() as conn:
        row = conn.execute(
            f"SELECT password_hash FROM project_passwords WHERE project_slug = {_placeholder()}", (project_slug,)
        ).fetchone()
    return row[0] if row else ""


def _fingerprint(password_hash: str) -> str:
    return hashlib.sha256(password_hash.encode()).hexdigest()[:24]


def is_set(project_slug: str) -> bool:
    return bool(_hash_of(project_slug))


def protected_slugs() -> set[str]:
    with db.get_connection() as conn:
        return {row[0] for row in conn.execute("SELECT project_slug FROM project_passwords").fetchall()}


def set_password(project_slug: str, password: str) -> None:
    """An empty password takes the door away again."""
    p = _placeholder()
    if not password:
        forget_project(project_slug)
        return
    hashed = users_store._hash(password)
    with db.get_connection() as conn:
        conn.execute(
            f"INSERT INTO project_passwords (project_slug, password_hash, changed_at) VALUES ({p}, {p}, {p}) "
            "ON CONFLICT (project_slug) DO UPDATE SET password_hash = excluded.password_hash, "
            "changed_at = excluded.changed_at",
            (project_slug, hashed, datetime.now(timezone.utc).isoformat(timespec="seconds")),
        )


def open_with(project_slug: str, password: str, request: Request) -> bool:
    hashed = _hash_of(project_slug)
    if not hashed or not bcrypt.checkpw(users_store._password_bytes(password), hashed.encode()):
        return False
    opened = dict(request.session.get(_SESSION_KEY) or {})
    opened[project_slug] = _fingerprint(hashed)
    request.session[_SESSION_KEY] = opened
    return True


def opened_any(request: Request) -> bool:
    return bool((request.scope.get("session") or {}).get(_SESSION_KEY))


def is_open(project_slug: str, request: Request | None) -> bool:
    if request is None:
        return False
    kept = ((request.scope.get("session") or {}).get(_SESSION_KEY) or {}).get(project_slug)
    if not kept:
        return False
    hashed = _hash_of(project_slug)
    return bool(hashed) and _fingerprint(hashed) == kept


def rename_project(old: str, new: str) -> None:
    if old == new:
        return
    p = _placeholder()
    with db.get_connection() as conn:
        conn.execute(f"DELETE FROM project_passwords WHERE project_slug = {p}", (new,))
        conn.execute(f"UPDATE project_passwords SET project_slug = {p} WHERE project_slug = {p}", (new, old))


def forget_project(slug: str) -> None:
    with db.get_connection() as conn:
        conn.execute(f"DELETE FROM project_passwords WHERE project_slug = {_placeholder()}", (slug,))
