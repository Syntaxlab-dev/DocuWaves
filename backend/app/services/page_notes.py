"""Internal notes on a page: "waiting for the new screenshots from Anna".

For whoever works on the page, never for readers: in the database and not in
the page's file, because the content repository may well be public. A review
comment (services/page_review.py) is about a passage of a text under review
and goes when that text is approved; a note is about the page and stays until
somebody deletes it.

A page is named by project, slug and version, like a scheduled publication
(services/scheduled_publish.py), and moves and goes with it.
"""
from datetime import datetime, timezone

from app.services import db

MAX_TEXT = 2000
MAX_NOTES = 100

_COLUMNS = ("id", "author", "text", "created_at")


def _p() -> str:
    return "%s" if db.is_postgres() else "?"


def listing(project_slug: str, page_slug: str, version: str) -> list[dict]:
    p = _p()
    with db.get_connection() as conn:
        rows = conn.execute(
            f"SELECT {', '.join(_COLUMNS)} FROM page_notes "
            f"WHERE project_slug = {p} AND page_slug = {p} AND version = {p} ORDER BY id",
            (project_slug, page_slug, version),
        ).fetchall()
    return [dict(zip(_COLUMNS, row, strict=True)) for row in rows]


def add(project_slug: str, page_slug: str, version: str, author: str, text: str) -> bool:
    """False when the page has as many as it may have."""
    if len(listing(project_slug, page_slug, version)) >= MAX_NOTES:
        return False
    p = _p()
    with db.get_connection() as conn:
        conn.execute(
            "INSERT INTO page_notes (project_slug, page_slug, version, author, text, created_at) "
            f"VALUES ({p},{p},{p},{p},{p},{p})",
            (project_slug, page_slug, version, author, text[:MAX_TEXT], datetime.now(timezone.utc).isoformat(timespec="seconds")),
        )
    return True


def delete(project_slug: str, page_slug: str, version: str, note_id: int) -> bool:
    p = _p()
    with db.get_connection() as conn:
        done = conn.execute(
            f"DELETE FROM page_notes WHERE id = {p} AND project_slug = {p} AND page_slug = {p} AND version = {p}",
            (note_id, project_slug, page_slug, version),
        )
    return done.rowcount > 0


def move(old: tuple[str, str, str], new: tuple[str, str, str]) -> None:
    """From one (project, page, version) to another."""
    if old == new:
        return
    p = _p()
    with db.get_connection() as conn:
        conn.execute(
            f"UPDATE page_notes SET project_slug = {p}, page_slug = {p}, version = {p} "
            f"WHERE project_slug = {p} AND page_slug = {p} AND version = {p}",
            (*new, *old),
        )


def forget_page(project_slug: str, page_slug: str, version: str) -> None:
    p = _p()
    with db.get_connection() as conn:
        conn.execute(
            f"DELETE FROM page_notes WHERE project_slug = {p} AND page_slug = {p} AND version = {p}",
            (project_slug, page_slug, version),
        )


def rename_project(old: str, new: str) -> None:
    with db.get_connection() as conn:
        conn.execute(f"UPDATE page_notes SET project_slug = {_p()} WHERE project_slug = {_p()}", (new, old))


def forget_project(slug: str) -> None:
    with db.get_connection() as conn:
        conn.execute(f"DELETE FROM page_notes WHERE project_slug = {_p()}", (slug,))
