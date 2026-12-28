"""Which pages are read, without watching anybody read them.

One number per page, language and day. No address, no account, no cookie, no
time of day, no referrer, and nothing that links two views: the table can
say "this page was opened 40 times on Tuesday" and nothing else.

Off unless PAGE_VIEWS=on, like the search statistics: a site whose privacy
policy says it counts nothing must not start because it was updated.

NOT COUNTED: signed-in accounts (authors looking at their own pages),
private projects, and browsers that ask not to be tracked (Do Not Track or
Global Privacy Control) -- the page itself decides that before it sends
anything (frontend lib/pageViews.ts), and it is checked here again. The
count comes from the page once it is on screen, so a crawler or a link
preview does not add to it.
"""
import threading
import time
from datetime import datetime, timedelta, timezone

from app.services import db
from app.settings import settings

RETENTION_DAYS = 400
_RATE_LIMIT = 60
_RATE_WINDOW_SECONDS = 60
_RATE_SWEEP_AT = 2048
_rate_lock = threading.Lock()
_rate_buckets: dict[str, list[float]] = {}


def is_enabled() -> bool:
    return settings.page_views_enabled


def _placeholder() -> str:
    return "%s" if db.is_postgres() else "?"


def rate_limited(client_key: str) -> bool:
    """So a script cannot make a page look popular. In memory only."""
    if not client_key:
        return False
    now = time.monotonic()
    cutoff = now - _RATE_WINDOW_SECONDS
    with _rate_lock:
        if len(_rate_buckets) > _RATE_SWEEP_AT:
            for key in [k for k, t in _rate_buckets.items() if not t or t[-1] < cutoff]:
                _rate_buckets.pop(key, None)
        recent = [t for t in _rate_buckets.get(client_key, []) if t >= cutoff]
        limited = len(recent) >= _RATE_LIMIT
        if not limited:
            recent.append(now)
        _rate_buckets[client_key] = recent
        return limited


def _today() -> datetime:
    return datetime.now(timezone.utc)


def record(project_slug: str, page_slug: str, language: str) -> None:
    p = _placeholder()
    today = _today().date().isoformat()
    with db.get_connection() as conn:
        counted = conn.execute(
            f"INSERT INTO page_views (project_slug, page_slug, language, day, views) VALUES ({p}, {p}, {p}, {p}, 1) "
            "ON CONFLICT (project_slug, page_slug, language, day) DO UPDATE SET views = page_views.views + 1 "
            "RETURNING views",
            (project_slug, page_slug, language, today),
        ).fetchone()
        if counted and counted[0] == 1:
            cutoff = (_today().date() - timedelta(days=RETENTION_DAYS)).isoformat()
            conn.execute(f"DELETE FROM page_views WHERE day < {p}", (cutoff,))


def top(days: int = 30, limit: int = 20) -> list[dict]:
    """The most opened pages of the last `days`, with the period before it,
    so a number says whether it is going up."""
    p = _placeholder()
    today = _today().date()
    since = (today - timedelta(days=days - 1)).isoformat()
    before = (today - timedelta(days=2 * days - 1)).isoformat()
    with db.get_connection() as conn:
        rows = conn.execute(
            f"SELECT v.project_slug, v.page_slug, SUM(CASE WHEN v.day >= {p} THEN v.views ELSE 0 END) AS now_views, "
            f"SUM(CASE WHEN v.day < {p} THEN v.views ELSE 0 END) AS then_views, "
            "(SELECT MIN(g.title) FROM pages g JOIN projects j ON j.id = g.project_id "
            "WHERE j.slug = v.project_slug AND g.slug = v.page_slug) AS title "
            f"FROM page_views v WHERE v.day >= {p} GROUP BY v.project_slug, v.page_slug "
            f"HAVING SUM(CASE WHEN v.day >= {p} THEN v.views ELSE 0 END) > 0 "
            f"ORDER BY now_views DESC, v.page_slug LIMIT {p}",
            (since, since, before, since, max(1, min(limit, 200))),
        ).fetchall()
    return [
        {"project_slug": r[0], "page_slug": r[1], "views": int(r[2]), "before": int(r[3]), "title": r[4] or r[1]}
        for r in rows
    ]


def by_day(days: int = 30) -> list[dict]:
    """Every day of the period, the empty ones too: a gap in a curve is
    a statement, a missing point is a mistake."""
    p = _placeholder()
    today = _today().date()
    first = today - timedelta(days=days - 1)
    with db.get_connection() as conn:
        rows = dict(
            conn.execute(
                f"SELECT day, SUM(views) FROM page_views WHERE day >= {p} GROUP BY day", (first.isoformat(),)
            ).fetchall()
        )
    wanted = [(first + timedelta(days=i)).isoformat() for i in range(days)]
    return [{"day": day, "views": int(rows.get(day, 0))} for day in wanted]


def total() -> int:
    with db.get_connection() as conn:
        return int(conn.execute("SELECT COALESCE(SUM(views), 0) FROM page_views").fetchone()[0])


def move(project_slug: str, old_slug: str, new_slug: str) -> None:
    """A renamed page keeps its numbers. Added to what the new address has,
    should it have been a page before."""
    if old_slug == new_slug:
        return
    p = _placeholder()
    with db.get_connection() as conn:
        conn.execute(
            "INSERT INTO page_views (project_slug, page_slug, language, day, views) "
            f"SELECT project_slug, {p}, language, day, views FROM page_views "
            f"WHERE project_slug = {p} AND page_slug = {p} "
            "ON CONFLICT (project_slug, page_slug, language, day) DO UPDATE SET views = page_views.views + excluded.views",
            (new_slug, project_slug, old_slug),
        )
        conn.execute(
            f"DELETE FROM page_views WHERE project_slug = {p} AND page_slug = {p}", (project_slug, old_slug)
        )


def rename_project(old: str, new: str) -> None:
    if old == new:
        return
    p = _placeholder()
    with db.get_connection() as conn:
        conn.execute(f"DELETE FROM page_views WHERE project_slug = {p}", (new,))
        conn.execute(f"UPDATE page_views SET project_slug = {p} WHERE project_slug = {p}", (new, old))


def forget_project(slug: str) -> None:
    with db.get_connection() as conn:
        conn.execute(f"DELETE FROM page_views WHERE project_slug = {_placeholder()}", (slug,))
