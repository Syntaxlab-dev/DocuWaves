"""What is planned, as a calendar to subscribe to: drafts that go live by
themselves, pages that expire, reviews that fall due.

A calendar program cannot sign in, so the address itself is the key, as with
the secret address of any other calendar. It is computed, not stored: signed
with the instance's own secret over the account and its password hash. So it
stops working when the account goes, may not open the admin area any more, or
changes its password -- which is also how to take back an address that got
into the wrong hands.
"""
import base64
import binascii
import hashlib
import hmac
from datetime import date, datetime, timedelta, timezone

from app.services import (
    db,
    page_expiry,
    pages_store,
    projects_store,
    review_due,
    scheduled_publish,
    session_secret,
    site_branding,
    site_languages,
    users_store,
)
from app.settings import settings

_WORDS = {
    "de": {"publish": "Wird veröffentlicht", "expires": "Läuft ab", "review": "Durchsicht fällig"},
    "en": {"publish": "Goes live", "expires": "Expires", "review": "Review due"},
}


def _signature(username: str) -> str:
    message = f"calendar\0{username}\0{users_store.credential_fingerprint(username)}".encode()
    return hmac.new(session_secret.get_or_create_secret().encode(), message, hashlib.sha256).hexdigest()[:40]


def address(username: str) -> str:
    """The path of this account's calendar."""
    name = base64.urlsafe_b64encode(username.encode()).decode().rstrip("=")
    return f"/api/public/calendar/{name}.{_signature(username)}.ics"


def account_of(key: str) -> str | None:
    """Whose calendar this is, None for a wrong or outdated address."""
    name, _, signature = key.rpartition(".")
    try:
        username = base64.urlsafe_b64decode(name + "=" * (-len(name) % 4)).decode()
    except (binascii.Error, ValueError):
        return None
    user = users_store.get_user(username)
    if user is None or not users_store.may_open_admin(user["role"]):
        return None
    return username if hmac.compare_digest(signature.encode(), _signature(username).encode()) else None


def _escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\r", "").replace("\n", "\\n")


def _fold(line: str) -> str:
    """Lines of at most 75 bytes (RFC 5545, 3.1), never cut inside a
    character."""
    parts, current = [], ""
    for char in line:
        if len((current + char).encode()) > (75 if not parts else 74):
            parts.append(current)
            current = ""
        current += char
    return "\r\n ".join([*parts, current])


def _event(kind: str, key: str, title: str, project: str, when: datetime | date, stamp: str, words: dict) -> list[str]:
    uid = hashlib.sha256(f"{kind}\0{key}".encode()).hexdigest()[:32]
    if isinstance(when, datetime):
        time = [f"DTSTART:{when:%Y%m%dT%H%M%SZ}", "DURATION:PT15M"]
    else:
        time = [f"DTSTART;VALUE=DATE:{when:%Y%m%d}", f"DTEND;VALUE=DATE:{when + timedelta(days=1):%Y%m%d}"]
    link = [f"URL:{settings.public_base_url}/admin"] if settings.public_base_url else []
    return [
        "BEGIN:VEVENT",
        f"UID:{uid}@docuwaves",
        f"DTSTAMP:{stamp}",
        *time,
        f"SUMMARY:{_escape(f'{words[kind]}: {title}')}",
        f"DESCRIPTION:{_escape(project)}",
        # A plan, not an appointment: it must not make anybody look busy.
        "TRANSP:TRANSPARENT",
        *link,
        "END:VEVENT",
    ]


def _entries() -> list[tuple[str, str, str, str, datetime | date]]:
    """(kind, key, title, project, when)"""
    projects = {project["id"]: project for project in projects_store.list_projects()}
    by_slug = {project["slug"]: project for project in projects.values()}
    found: list[tuple[str, str, str, str, datetime | date]] = []
    for plan in scheduled_publish.upcoming():
        project = by_slug.get(plan["project_slug"])
        moment = scheduled_publish.parse(plan["publish_at"])
        if project is None or moment is None:
            continue
        page = pages_store.get_page_by_slug(project["id"], plan["page_slug"], plan["language"], plan["version"])
        key = "/".join((plan["project_slug"], plan["version"], plan["page_slug"], plan["language"]))
        found.append(("publish", key, page["title"] if page else plan["page_slug"], project["name"], moment))
    published = "TRUE" if db.is_postgres() else "1"
    p = "%s" if db.is_postgres() else "?"
    with db.get_connection() as conn:
        rows = conn.execute(
            f"SELECT project_id, version, slug, language, title, meta FROM pages "
            f"WHERE published = {published} AND meta LIKE {p}",
            ("%expires%",),
        ).fetchall()
    for project_id, version, slug, language, title, meta in rows:
        project = projects.get(project_id)
        expires = pages_store._parse_meta(meta).get("expires")
        if project and expires and page_expiry.is_working_version(project, version):
            key = f"{project['slug']}/{version}/{slug}/{language}"
            found.append(("expires", key, title, project["name"], date.fromisoformat(expires)))
    # Everything that will be due within a year. A page never reviewed at all
    # has no day it falls on, and stays with the list in the admin area.
    today = datetime.now(timezone.utc).date()
    for page in review_due.due_pages(today + timedelta(days=365)):
        if page["days_overdue"] is not None:
            day = date.fromisoformat(page["reviewed_at"][:10]) + timedelta(days=page["review_every_days"])
            key = f"{page['project_slug']}/{page['slug']}/{page['language']}"
            found.append(("review", key, page["title"], page["project_name"], day))
    return found


def render() -> str:
    words = _WORDS["de" if site_languages.default_language().startswith("de") else "en"]
    stamp = f"{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}"
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//DocuWaves//Calendar//EN",
        "CALSCALE:GREGORIAN",
        f"X-WR-CALNAME:{_escape(site_branding.read_branding().get('name') or 'DocuWaves')}",
        "REFRESH-INTERVAL;VALUE=DURATION:PT6H",
        "X-PUBLISHED-TTL:PT6H",
    ]
    for kind, key, title, project, when in sorted(_entries(), key=lambda e: f"{e[4]:%Y%m%d}"):
        lines += _event(kind, key, title, project, when, stamp, words)
    lines.append("END:VCALENDAR")
    return "\r\n".join(_fold(line) for line in lines) + "\r\n"
