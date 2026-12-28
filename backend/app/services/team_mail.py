"""The e-mails that no single event causes: somebody was mentioned, a page
has been waiting for approval for days, the week in one message.

Same rules as services/mail_notifications.py, which this builds on: nothing
without an SMTP server, an address and a ticked box, never a page's text, and
never a failure anybody but the log sees.
"""
import logging
from datetime import date, datetime, timedelta, timezone

from app.services import (
    activity,
    api_tokens_store,
    db,
    mail_notifications,
    mailer,
    mentions,
    page_review,
    pages_store,
    projects_store,
    review_due,
    search_gaps,
    users_store,
)
from app.settings import settings

log = logging.getLogger("docuwaves")

# A reminder after this many days of waiting, and then no more: a fourth one
# says nothing the third did not.
REMIND_AFTER = (3, 7, 14)
_WEEKDAY = 0  # Monday
_FROM_HOUR = 6  # UTC: read with the first coffee, not at midnight
_LISTED = 10

_TEXT = {
    "de": {
        "mentioned": "{who} hat dich erwähnt: {title}",
        "reminder": "Wartet seit {n} Tagen auf Freigabe: {title}",
        "project": "Projekt",
        "submitted": "Eingereicht von",
        "open": "Öffnen",
        "weekly": "Die Woche in der Dokumentation",
        "changed": "{n} Seiten geändert",
        "waiting": "{n} warten auf Freigabe",
        "due": "{n} sind zur Durchsicht fällig",
        "expiring": "{n} laufen in den nächsten 14 Tagen ab",
        "gaps": "Gesucht und nicht gefunden",
        "more": "und {n} weitere",
        "times": "{n}-mal",
        "token": "API-Token „{name}“ läuft in {n} Tagen ab",
        "tokenBody": "Danach bekommt alles, was ihn benutzt, keine Antwort mehr. Ein neuer Token ersetzt ihn, verlängern lässt er sich nicht.",
        "footer": "Diese Benachrichtigung kannst du in DocuWaves unter „Konto“ abbestellen.",
    },
    "en": {
        "mentioned": "{who} mentioned you: {title}",
        "reminder": "Waiting for approval for {n} days: {title}",
        "project": "Project",
        "submitted": "Submitted by",
        "open": "Open",
        "weekly": "The week in your documentation",
        "changed": "{n} pages changed",
        "waiting": "{n} waiting for approval",
        "due": "{n} due for a review",
        "expiring": "{n} expire within 14 days",
        "gaps": "Searched for and not found",
        "more": "and {n} more",
        "times": "{n} times",
        "token": "API token \"{name}\" expires in {n} days",
        "tokenBody": "After that, whatever uses it gets no answer any more. A new token replaces it; it cannot be extended.",
        "footer": "You can turn this notification off in DocuWaves under Account.",
    },
}


def _t() -> dict[str, str]:
    return _TEXT[mail_notifications._lang()]


def _close(lines: list[str], path: str = "/admin") -> str:
    if settings.public_base_url:
        lines += ["", f"{_t()['open']}: {settings.public_base_url}{path}"]
    return "\n".join([*lines, "", "-- ", _t()["footer"]]) + "\n"


# ---- Mentions ----


def mentioned(text: str, page: dict, project: dict, author: str) -> None:
    """Tells everybody the note or comment names. Never raises: the note is
    saved, and a mail server must not make it look as if it were not."""
    try:
        names = [name for name in mentions.find(text) if name != author]
        if not names or not mailer.is_enabled():
            return
        t = _t()
        subject = t["mentioned"].replace("{who}", author).replace("{title}", page["title"])
        body = _close([subject, f"{t['project']}: {project['name']}", "", text])
        for account in mail_notifications.recipients("mentioned", exclude=author):
            if account["username"] in names:
                mailer.send(account["email"], subject, body)
    except Exception:  # noqa: BLE001
        log.exception("E-mail about a mention failed")


# ---- Reminders ----


def remind_reviewers(today: date) -> int:
    """How many pages were reminded of today."""
    reminded = 0
    t = _t()
    for entry in page_review.queue():
        try:
            waiting = (today - date.fromisoformat(entry["submitted_at"][:10])).days
        except ValueError:
            continue
        if waiting not in REMIND_AFTER:
            continue
        reminded += 1
        subject = t["reminder"].replace("{n}", str(waiting)).replace("{title}", entry["title"])
        lines = [subject, f"{t['project']}: {entry['project_name']}"]
        if entry["submitted_by"]:
            lines.append(f"{t['submitted']}: {entry['submitted_by']}")
        body = _close(lines, "/admin/reviews")
        for account in mail_notifications.recipients("review_requested", exclude=entry["submitted_by"]):
            mailer.send(account["email"], subject, body)
    return reminded


def warn_about_tokens(today: date) -> int:
    """For administrators only: nobody else can do anything about it."""
    t = _t()
    warned = 0
    for token in api_tokens_store.expiring(today):
        if token["days_left"] not in api_tokens_store.MAIL_DAYS:
            continue
        warned += 1
        subject = t["token"].replace("{n}", str(token["days_left"])).replace("{name}", token["name"])
        body = _close([subject, "", t["tokenBody"]], "/admin/tokens")
        for account in mail_notifications.recipients("token_expiring"):
            if users_store.is_admin(account["role"]):
                mailer.send(account["email"], subject, body)
    return warned


# ---- The week ----


def _expiring(today: date) -> list[str]:
    """Titles of the pages whose last day is within two weeks."""
    until = (today + timedelta(days=14)).isoformat()
    published = "TRUE" if db.is_postgres() else "1"
    p = "%s" if db.is_postgres() else "?"
    with db.get_connection() as conn:
        rows = conn.execute(
            f"SELECT title, meta FROM pages WHERE published = {published} AND meta LIKE {p}", ("%expires%",)
        ).fetchall()
    return [
        title for title, meta in rows if today.isoformat() <= pages_store._parse_meta(meta).get("expires", "") <= until
    ]


def weekly_text(today: date) -> str:
    """What happened and what is waiting, "" when there is nothing to say."""
    t = _t()
    since = (today - timedelta(days=7)).isoformat()
    changed: dict[tuple, str] = {}
    for entry in activity.recent(activity.MAX_LIMIT):
        if entry["date"][:10] < since:
            break
        for page in entry["pages"]:
            if page["title"]:
                changed.setdefault((page["project_slug"], page["slug"]), f"{page['title']} ({page['project_name']})")
    names = {project["slug"]: project["name"] for project in projects_store.list_projects()}
    sections = [
        ("changed", list(changed.values())),
        ("waiting", [f"{e['title']} ({e['project_name']})" for e in page_review.queue()]),
        ("due", [f"{p['title']} ({p['project_name']})" for p in review_due.due_pages(today)]),
        ("expiring", _expiring(today)),
    ]
    lines: list[str] = []
    for key, entries in sections:
        if entries:
            lines += ["", t[key].replace("{n}", str(len(entries))) + ":", *_listed(entries)]
    gaps = [gap for gap in search_gaps.top(50) if gap["last_seen"][:10] >= since][:5] if search_gaps.is_enabled() else []
    if gaps:
        lines += ["", f"{t['gaps']}:"]
        for gap in gaps:
            where = f", {names[gap['project_slug']]}" if gap["project_slug"] in names else ""
            lines.append(f"- {gap['query']} ({t['times'].replace('{n}', str(gap['hits']))}{where})")
    return _close([t["weekly"], *lines]) if lines else ""


def _listed(entries: list[str]) -> list[str]:
    shown = [f"- {entry}" for entry in entries[:_LISTED]]
    if len(entries) > _LISTED:
        shown.append(f"- {_t()['more'].replace('{n}', str(len(entries) - _LISTED))}")
    return shown


def send_weekly(today: date) -> int:
    accounts = mail_notifications.recipients("weekly")
    text = weekly_text(today) if accounts else ""
    if not text:
        return 0
    for account in accounts:
        mailer.send(account["email"], _t()["weekly"], text)
    return len(accounts)


# ---- When ----


def _claim(name: str, day: date) -> bool:
    """True once per name and day, also across restarts and across two
    processes on one database: the one whose write changes the row has it."""
    p = "%s" if db.is_postgres() else "?"
    with db.get_connection() as conn:
        done = conn.execute(
            f"INSERT INTO job_runs (name, day) VALUES ({p}, {p}) "
            "ON CONFLICT (name) DO UPDATE SET day = excluded.day WHERE job_runs.day < excluded.day",
            (name, day.isoformat()),
        )
    return done.rowcount > 0


def run_due(now: datetime | None = None) -> None:
    """Called every few minutes; does each thing once on its day. A Monday
    the instance was down is made up for on Tuesday, not forgotten."""
    now = now or datetime.now(timezone.utc)
    if not mailer.is_enabled() or now.hour < _FROM_HOUR:
        return
    today = now.date()
    if _claim("review-reminders", today):
        remind_reviewers(today)
    if _claim("token-warnings", today):
        warn_about_tokens(today)
    if _claim("weekly", today - timedelta(days=(today.weekday() - _WEEKDAY) % 7)):
        send_weekly(today)
