"""What readers searched for and found: the other half of search_gaps.py.

The same rules, by the same functions: the words, the language and the
project, never who; nothing from signed-in accounts or private projects;
nothing that looks personal. Counted per month and kept for a year, so the
admin can see what the documentation is used for. Off until somebody sets
SEARCH_STATS=on (settings.py says why).

The most frequent ones are also offered to readers before they type
(popular()). That is text by strangers on a public page, so a search is only
offered when every word of it is a word of the published documentation
anyway -- nobody can put a message there by searching for it often.
"""
import re
from datetime import datetime, timedelta, timezone

from app.services import db, search_gaps, search_suggest
from app.settings import settings

RETENTION_DAYS = 365
_MAX_ROWS = 20_000
#: Fewer than this is one person looking twice.
_POPULAR_FROM = 3
_POPULAR_DAYS = 92


def is_enabled() -> bool:
    return settings.search_stats_enabled


def _placeholder() -> str:
    return "%s" if db.is_postgres() else "?"


def _month(days_ago: int = 0) -> str:
    return (datetime.now(timezone.utc) - timedelta(days=days_ago)).strftime("%Y-%m")


def record(query: str, language: str = "", project_slug: str = "", client_key: str = "") -> bool:
    """Counts one search that found something. True when it was counted."""
    if not is_enabled():
        return False
    text = search_gaps.normalise(query)
    if not text or search_gaps.rate_limited(client_key):
        return False
    p = _placeholder()
    key = (text, language or "", project_slug or "", _month())
    with db.get_connection() as conn:
        updated = conn.execute(
            f"UPDATE search_stats SET hits = hits + 1 "
            f"WHERE query = {p} AND language = {p} AND project_slug = {p} AND month = {p}",
            key,
        )
        if updated.rowcount == 0:
            conn.execute(
                f"INSERT INTO search_stats (query, language, project_slug, month, hits) VALUES ({p},{p},{p},{p},1)", key
            )
            conn.execute(f"DELETE FROM search_stats WHERE month < {p}", (_month(RETENTION_DAYS),))
            count = conn.execute("SELECT COUNT(*) FROM search_stats").fetchone()[0]
            if count > _MAX_ROWS:
                conn.execute(
                    f"DELETE FROM search_stats WHERE id IN "
                    f"(SELECT id FROM search_stats ORDER BY month, hits LIMIT {p})",
                    (count - _MAX_ROWS,),
                )
    return True


def top(limit: int = 50, days: int = RETENTION_DAYS) -> list[dict]:
    p = _placeholder()
    with db.get_connection() as conn:
        rows = conn.execute(
            f"SELECT query, language, project_slug, SUM(hits) AS total, MAX(month) FROM search_stats "
            f"WHERE month >= {p} GROUP BY query, language, project_slug ORDER BY total DESC, query LIMIT {p}",
            (_month(days), max(1, min(limit, 500))),
        ).fetchall()
    return [{"query": r[0], "language": r[1], "project_slug": r[2], "hits": int(r[3]), "last_month": r[4]} for r in rows]


def months() -> list[dict]:
    """Searches per month, oldest first: found ones only, the gaps have
    their own list."""
    with db.get_connection() as conn:
        rows = conn.execute("SELECT month, SUM(hits) FROM search_stats GROUP BY month ORDER BY month").fetchall()
    return [{"month": r[0], "hits": int(r[1])} for r in rows]


def popular(language: str, limit: int = 5) -> list[str]:
    if not is_enabled():
        return []
    vocabulary = search_suggest.vocabulary()
    result = []
    for row in top(200, _POPULAR_DAYS):
        if row["hits"] < _POPULAR_FROM or row["language"] != (language or ""):
            continue
        words = re.findall(r"\w+", row["query"])
        if words and all(search_suggest.fold(w) in vocabulary.words for w in words) and row["query"] not in result:
            result.append(row["query"])
    return result[:limit]


def clear() -> int:
    with db.get_connection() as conn:
        return conn.execute("DELETE FROM search_stats").rowcount
