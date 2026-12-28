"""What readers searched for and did not find: the gaps radar.

A search that finds nothing is the clearest signal a documentation site
gets that a page is missing -- the reader said, in their own words, what
they were looking for. This keeps a tally of those words and shows it under
"Insights" in the admin area.

WHAT IS STORED, and only this: the search words (normalised, at most 100
characters), the language and project they were searched in, how often, and
the first and last day. No address, no account, no time of day, no link
between two searches -- a row says "17 searches for 'proxy einrichten'",
never who searched. Rows not seen for 90 days are dropped, and the admin can
clear the list at any time.

WHAT IS NOT RECORDED:
- searches by signed-in accounts: they may be looking for something in a
  private project, and internal words are not reader feedback;
- searches scoped to a private project (the same reason, for a stranger who
  cannot see it anyway -- they get the 404 answer, see visibility.py);
- the search-as-you-type box: it searches every few keystrokes, and "kub",
  "kube", "kuber" are not three gaps. Only the full results page records
  (`record=1` on the request);
- anything that looks like an e-mail address or a long number (a customer
  or order number, a phone number): a search box is where people paste
  things, and those are the things most likely to be personal.

On by default; SEARCH_GAPS=off switches it off entirely (nothing is
written, and the admin list says so).
"""
import re
import threading
import time
from datetime import datetime, timedelta, timezone

from app.services import db, projects_store, search_suggest, webhooks
from app.settings import settings

MAX_QUERY_LENGTH = 100
RETENTION_DAYS = 90
# The table is a top list, not a log: past this many distinct searches the
# least recently seen go first.
_MAX_ROWS = 5000
_MIN_QUERY_LENGTH = 2

_PERSONAL = re.compile(r"@|\d{6,}|\d[\d\s/-]{8,}\d")

_RATE_LIMIT = 30
_RATE_WINDOW_SECONDS = 60
_RATE_SWEEP_AT = 2048
_rate_lock = threading.Lock()
_rate_buckets: dict[str, list[float]] = {}


def is_enabled() -> bool:
    return settings.search_gaps_enabled


def _placeholder() -> str:
    return "%s" if db.is_postgres() else "?"


def normalise(query: str) -> str:
    """Lower case, inner whitespace collapsed, clipped. "" for anything not
    worth keeping: too short, or looking like personal data."""
    text = " ".join((query or "").split()).lower()[:MAX_QUERY_LENGTH].strip()
    if len(text) < _MIN_QUERY_LENGTH or _PERSONAL.search(text):
        return ""
    return text


def rate_limited(client_key: str) -> bool:
    """A script hammering the search endpoint must not be able to fill the
    list with its own words. Counted in memory only, like every other rate
    limit here; the key is never written."""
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


def _today() -> str:
    return datetime.now(timezone.utc).date().isoformat()


def record(query: str, language: str = "", project_slug: str = "", client_key: str = "") -> bool:
    """Counts one search that found nothing. True when it was counted."""
    if not is_enabled():
        return False
    text = normalise(query)
    if not text or rate_limited(client_key):
        return False
    p = _placeholder()
    today = _today()
    with db.get_connection() as conn:
        updated = conn.execute(
            f"UPDATE search_gaps SET hits = hits + 1, last_seen = {p} "
            f"WHERE query = {p} AND language = {p} AND project_slug = {p} RETURNING hits",
            (today, text, language or "", project_slug or ""),
        ).fetchone()
        if updated is None:
            conn.execute(
                f"INSERT INTO search_gaps (query, language, project_slug, hits, first_seen, last_seen) "
                f"VALUES ({p},{p},{p},1,{p},{p})",
                (text, language or "", project_slug or "", today, today),
            )
            _trim(conn)
    if updated is not None and updated[0] == webhooks.GAP_HITS:
        webhooks.notify_search_gap(
            text, language or "", projects_store.get_project_by_slug(project_slug) if project_slug else None
        )
    return True


def _trim(conn) -> None:
    p = _placeholder()
    cutoff = (datetime.now(timezone.utc).date() - timedelta(days=RETENTION_DAYS)).isoformat()
    conn.execute(f"DELETE FROM search_gaps WHERE last_seen < {p}", (cutoff,))
    count = conn.execute("SELECT COUNT(*) FROM search_gaps").fetchone()[0]
    if count > _MAX_ROWS:
        conn.execute(
            f"DELETE FROM search_gaps WHERE id IN (SELECT id FROM search_gaps ORDER BY last_seen, hits LIMIT {p})",
            (count - _MAX_ROWS,),
        )


def _same_key(query: str) -> str:
    """The same for "Proxy einrichten", "proxys einrichten" typed the other
    way round, and an umlaut written as two letters."""
    words = []
    for word in re.findall(r"\w+", query):
        word = search_suggest.fold(word)
        for letters, letter in (("ae", "a"), ("oe", "o"), ("ue", "u"), ("ß", "ss")):
            word = word.replace(letters, letter)
        words.append(word)
    return " ".join(sorted(set(words)))


def _groups() -> list[list[tuple]]:
    """All rows, the ones that ask for the same thing together: one missing
    page is one line in the list, however it was typed. Most asked first."""
    with db.get_connection() as conn:
        _trim(conn)
        rows = conn.execute(
            "SELECT id, query, language, project_slug, hits, first_seen, last_seen FROM search_gaps "
            "ORDER BY hits DESC, last_seen DESC, id"
        ).fetchall()
    groups: dict[tuple, list[tuple]] = {}
    # Only keys of about the same length and beginning are compared letter by
    # letter; every key against every other would be 25 million comparisons.
    by_start: dict[tuple, list[str]] = {}
    for row in rows:
        key = _same_key(row[1]) or row[1]
        scope = (row[2], row[3])
        if (*scope, key) not in groups and len(key) > 5:
            near = by_start.get((*scope, key[:3]), [])
            key = next((k for k in near if search_suggest.distance(k, key, 1) <= 1), key)
        if (*scope, key) not in groups:
            by_start.setdefault((*scope, key[:3]), []).append(key)
        groups.setdefault((*scope, key), []).append(row)
    return sorted(groups.values(), key=lambda g: (sum(r[4] for r in g), max(r[6] for r in g)), reverse=True)


def top(limit: int = 50) -> list[dict]:
    """Most searched first; ties by the most recent. `also`: other ways the
    same thing was typed, already counted in `hits`."""
    return [
        {
            "id": g[0][0], "query": g[0][1], "language": g[0][2], "project_slug": g[0][3],
            "hits": sum(r[4] for r in g), "first_seen": min(r[5] for r in g), "last_seen": max(r[6] for r in g),
            "also": [r[1] for r in g[1:]],
        }
        for g in _groups()[: max(1, min(limit, 500))]
    ]


def forget(gap_id: int | None = None) -> int:
    """Removes one entry (a page now covers it) with everything counted under
    it, or -- with no id -- all."""
    p = _placeholder()
    ids = [] if gap_id is None else next(([r[0] for r in g] for g in _groups() if any(r[0] == gap_id for r in g)), [])
    with db.get_connection() as conn:
        if gap_id is None:
            return conn.execute("DELETE FROM search_gaps").rowcount
        for row_id in ids:
            conn.execute(f"DELETE FROM search_gaps WHERE id = {p}", (row_id,))
    return len(ids)


def reset_rate_limits() -> None:
    """Tests only."""
    with _rate_lock:
        _rate_buckets.clear()
