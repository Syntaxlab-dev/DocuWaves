"""Tell another service when documentation changes: a Discord, Slack,
Microsoft Teams or Matrix channel, or any URL that accepts JSON.

WHERE IT IS CONFIGURED: environment variables (WEBHOOK_URLS, WEBHOOK_EVENTS,
WEBHOOK_SECRET), for the same reason the chat key is -- a webhook URL is a
credential (whoever has a Discord webhook URL can post to that channel), and
everything edited in the admin UI is written to _site.yml in a repository
built to be cloned.

WHAT TRIGGERS IT: a page's state CHANGING, never a save as such. The editor
calls "publish" after every save whether or not anything about the published
state changed; announcing each of those would post to a channel every time
someone fixes a typo. So:

- published    a page went from draft to published   (on by default)
- updated      a published page's title or text changed
- unpublished  a published page went back to draft, or was deleted
- review_requested  a page (or changes to a live page) was submitted for
                    approval (services/page_review.py)
- review_decided    a submission was approved or sent back
- feedback     a reader left a note under a page (or, with notes switched
               off, said it did not help)
- search_gap   readers searched for the same thing three times and found
               nothing. Not the first time: a typo is not news

ONE ADDRESS, ITS OWN CHOICE. An address may end in a fragment that says
what it wants: `#matrix&project=handbook+api&events=published+feedback`.
Without `events` it gets what WEBHOOK_EVENTS names, without `project` every
project. `+` between values, because WEBHOOK_URLS itself is split at commas.

The two review events are for a team's own channel and are off unless
WEBHOOK_EVENTS names them. They carry no text from the page -- what waits
for approval is by definition not published yet -- only its title, whether
it is a new page or a change, the decision, and the admin address.

WHAT IT MUST NEVER DO: slow a save down or fail it. Delivery runs on a small
background pool with a short timeout. What fails for a reason that may pass
(no connection, 408, 429, 5xx) is tried again after 5 seconds, a minute, ten
minutes and an hour; then it is a line in the log and in the list under
Settings, not an error the author sees. Retries live in memory: a restart in
between ends them.

WHAT IS SENT: the page's title, project, language, version, a short summary
of its opening prose, and its public URL when PUBLIC_BASE_URL is set (there
is no request to take the address from here). Nothing about who made the
change -- the public site never says that either (see PublicPage).
"""
import hashlib
import hmac
import json
import logging
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from urllib.parse import parse_qsl, quote, unquote, urlencode, urlsplit, urlunsplit

import requests

from app.services import db
from app.settings import settings

log = logging.getLogger("docuwaves")

EVENTS = (
    "published", "updated", "unpublished", "review_requested", "review_decided", "feedback", "search_gap",
)
_REVIEW_EVENTS = ("review_requested", "review_decided")
_TIMEOUT_SECONDS = 5
#: How long to wait before each further attempt.
RETRY_DELAYS = (5, 60, 600, 3600)
_RETRYABLE = (408, 429)
#: How many deliveries the list under Settings remembers.
LOG_ENTRIES = 300
#: The search that is announced is the one asked for this often.
GAP_HITS = 3
_OK, _FAILED, _WAITING = 1, 0, 2
_STARTED = datetime.now(timezone.utc).isoformat(timespec="seconds")
_SUMMARY_CHARS = 280

# Two workers: deliveries are rare and small, and a stuck endpoint should not
# be able to start an unbounded number of threads.
_pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="webhook")

_LABELS = {
    "de": {
        "published": "Neu veröffentlicht",
        "updated": "Aktualisiert",
        "unpublished": "Zurückgezogen",
        "review_requested": "Wartet auf Freigabe",
        "approved": "Freigegeben",
        "changes_requested": "Änderungen angefordert",
        "helpful": "Leserstimme: hilfreich",
        "not_helpful": "Leserstimme: nicht hilfreich",
        "search_gap": "Mehrfach gesucht, nichts gefunden",
        "test": "Test: DocuWaves erreicht diese Adresse",
        "open": "Seite öffnen",
    },
    "en": {
        "published": "Published",
        "updated": "Updated",
        "unpublished": "Unpublished",
        "review_requested": "Waiting for approval",
        "approved": "Approved",
        "changes_requested": "Changes requested",
        "helpful": "A reader says: helpful",
        "not_helpful": "A reader says: not helpful",
        "search_gap": "Searched for repeatedly, nothing found",
        "test": "Test: DocuWaves reaches this address",
        "open": "Open the page",
    },
}
_DISCORD_COLOURS = {
    "published": 0x16A34A,
    "updated": 0x4F6DF5,
    "unpublished": 0x6B7280,
    "review_requested": 0x0EA5E9,
    "approved": 0x16A34A,
    "changes_requested": 0xDC2626,
    "helpful": 0x16A34A,
    "not_helpful": 0xD97706,
    "search_gap": 0xD97706,
    "test": 0x4F6DF5,
}

# Adaptive Card colour names for the label line in Teams.
_TEAMS_COLOURS = {
    "published": "Good",
    "updated": "Accent",
    "unpublished": "Default",
    "review_requested": "Accent",
    "approved": "Good",
    "changes_requested": "Attention",
    "helpful": "Good",
    "not_helpful": "Warning",
    "search_gap": "Warning",
    "test": "Accent",
}


def is_enabled() -> bool:
    return bool(settings.webhook_urls)


def notify(
    event: str,
    page: dict,
    project: dict,
    category: dict | None = None,
    review: dict | None = None,
    *,
    actor: str = "",
    submitter: str = "",
    comment: str = "",
) -> None:
    """Queue one event for every configured URL. Returns at once. `review`
    is the review events' own part: {"kind": "new"|"change"} for a request,
    {"decision": "approved"|"changes_requested"} for a decision.

    The same event goes to the e-mail notifications first
    (services/mail_notifications.py), which have their own rules -- private
    projects included, since every recipient is an account that may read
    them. `actor` (who did it), `submitter` (whose submission was decided)
    and `comment` (a reviewer's) are for those messages only: none of them
    is ever put into a webhook's payload."""
    from app.services import mail_notifications

    mail_notifications.notify(event, page, project, review, actor, submitter, comment)
    urls = _wanting(event, project.get("slug", ""))
    if not urls:
        return
    # Never about a private project: the channel's members are unknown
    # (services/visibility.py).
    if project.get("private"):
        return
    data = _event_data(event, page, project, category)
    if event in _REVIEW_EVENTS:
        # Not published, so not announced: no summary, and the public URL
        # only when the page is live (it is, for a change to a live page).
        data["page"]["summary"] = ""
        if not page.get("published"):
            data["page"]["url"] = ""
        data["review"] = dict(review or {})
        data["admin_url"] = f"{settings.public_base_url}/admin" if settings.public_base_url else ""
    for url in urls:
        _pool.submit(_deliver, url, event, data)


def _wanting(event: str, project_slug: str) -> list[str]:
    """The addresses that asked for this event about this project."""
    if event not in EVENTS:
        return []
    found = []
    for url in settings.webhook_urls:
        wish = _wish(url)
        if event not in (wish["events"] or settings.webhook_events):
            continue
        if wish["projects"] and project_slug not in wish["projects"]:
            continue
        found.append(url)
    return found


def _admin_url(path: str = "/admin") -> str:
    return f"{settings.public_base_url}{path}" if settings.public_base_url else ""


def notify_feedback(page: dict, project: dict, helpful: bool, comment: str) -> None:
    """A reader said something about a page. The note goes along word for
    word: it is the point, and the channel is the team's own."""
    urls = [] if project.get("private") else _wanting("feedback", project["slug"])
    if not urls:
        return
    data = _event_data("feedback", page, project, None)
    data["page"]["summary"] = ""
    data["feedback"] = {"helpful": helpful, "comment": comment}
    data["admin_url"] = _admin_url("/admin/insights")
    for url in urls:
        _pool.submit(_deliver, url, "feedback", data)


def notify_search_gap(query: str, language: str, project: dict | None) -> None:
    urls = _wanting("search_gap", (project or {}).get("slug", ""))
    if not urls:
        return
    data = {
        "event": "search_gap",
        "occurred_at": datetime.now(timezone.utc).isoformat(),
        "search": {"query": query, "language": language, "times": GAP_HITS},
        "project": {"name": project["name"], "slug": project["slug"]} if project else None,
        "admin_url": _admin_url("/admin/insights"),
    }
    for url in urls:
        _pool.submit(_deliver, url, "search_gap", data)


def _event_data(event: str, page: dict, project: dict, category: dict | None) -> dict:
    from app.services import prose, snippets  # local: only needed here

    body = snippets.resolve(
        page.get("markdown_content", ""), project.get("slug", ""), page.get("version", ""), page.get("language", "")
    )
    return {
        "event": event,
        "occurred_at": datetime.now(timezone.utc).isoformat(),
        "page": {
            "title": page.get("title", ""),
            "slug": page.get("slug", ""),
            "language": page.get("language", ""),
            "version": page.get("version", ""),
            "summary": prose.first_paragraph(body, _SUMMARY_CHARS),
            "url": page_url(page, project),
        },
        "project": {"name": project.get("name", ""), "slug": project.get("slug", "")},
        "category": {"name": category.get("name", ""), "slug": category.get("slug", "")} if category else None,
    }


def page_url(page: dict, project: dict) -> str:
    """The page's public address, or "" when PUBLIC_BASE_URL is not set --
    the same shape the site itself uses: language prefix on a multilingual
    instance, version segment only for a non-default version."""
    if not settings.public_base_url:
        return ""
    from app.services import content_versions, site_languages

    version = page.get("version", "") or ""
    default = content_versions.default_version(project.get("slug", ""))
    segments = ["p", project.get("slug", "")]
    if version and version != default:
        segments.append(version)
    segments += ["pages", page.get("slug", "")]
    lang = page.get("language", "") or site_languages.default_language()
    prefix = f"/{lang}" if site_languages.is_multilingual() else ""
    return settings.public_base_url + prefix + "".join(f"/{quote(s, safe='')}" for s in segments if s)


# ---- Formats ----


_FORMATS = ("discord", "slack", "teams", "matrix", "json")


def _wish(url: str) -> dict:
    """What the fragment asks for: {format, events, projects}, each empty
    when it does not say. Unknown words are ignored rather than fatal: they
    are a typo in an environment variable, and the list under Settings shows
    what was understood."""
    wish: dict = {"format": "", "events": frozenset(), "projects": frozenset()}
    for part in url.partition("#")[2].split("&"):
        name, _, value = part.partition("=")
        values = [unquote(v) for v in value.split("+") if v]
        if not value and name.lower() in _FORMATS:
            wish["format"] = name.lower()
        elif name.lower() == "events":
            wish["events"] = frozenset(v.lower() for v in values if v.lower() in EVENTS)
        elif name.lower() in ("project", "projects"):
            wish["projects"] = frozenset(values)
    return wish


def _target(url: str) -> tuple[str, str]:
    """(format, the address to send to). The format follows the host, or a
    fragment naming it (`https://hookshot.example.org/webhook/abc#matrix`)
    for a service whose address does not give it away. The fragment is
    taken off: it was never meant for the receiving server."""
    address = url.partition("#")[0]
    named = _wish(url)["format"]
    if named:
        return named, address
    parts = urlsplit(address)
    host = (parts.hostname or "").lower()
    if host.endswith("discord.com") or host.endswith("discordapp.com"):
        return "discord", address
    if host == "hooks.slack.com":
        return "slack", address
    # Teams: the old "Incoming Webhook" connectors (*.webhook.office.com) and
    # the Workflows that replace them (Power Automate, on logic.azure.com or
    # *.api.powerplatform.com). Both take the same Adaptive Card message.
    if (
        host.endswith(".webhook.office.com")
        or host.endswith(".logic.azure.com")
        or host.endswith(".api.powerplatform.com")
    ):
        return "teams", address
    if "/_matrix/client/" in parts.path:
        return "matrix", address
    return "json", address


def _kind(url: str) -> str:
    return _target(url)[0]


def _label_key(event: str, data: dict) -> str:
    """What the message says happened: a decision is named by its outcome."""
    if event == "review_decided":
        return data.get("review", {}).get("decision") or "approved"
    if event == "feedback":
        return "helpful" if data["feedback"]["helpful"] else "not_helpful"
    return event


def _shown(event: str, data: dict) -> tuple[dict, dict]:
    """(page, project) as the chat formats show them. A search has no page:
    the words take the place of its title."""
    page = dict(data.get("page") or {"title": "", "summary": "", "url": ""})
    if event == "search_gap":
        page["title"] = f"\u201c{data['search']['query']}\u201d"
    if event == "feedback":
        page["summary"] = data["feedback"]["comment"]
    return page, data.get("project") or {"name": _site_name(), "slug": ""}


def _site_name() -> str:
    from app.services import site_branding

    return site_branding.read_branding()["name"]


def _label(key: str) -> str:
    from app.services import site_languages

    lang = "de" if site_languages.default_language().startswith("de") else "en"
    return _LABELS[lang][key]


def build_body(url: str, event: str, data: dict) -> dict:
    if _kind(url) == "json":
        return data
    page, project = _shown(event, data)
    key = _label_key(event, data)
    label = _label(key)
    link = page["url"] or data.get("admin_url", "")
    if _kind(url) == "discord":
        embed = {
            "title": page["title"][:256],
            "description": page["summary"][:2000],
            "color": _DISCORD_COLOURS[key],
            "footer": {"text": project["name"][:2048]},
        }
        if link:
            embed["url"] = link
        # allowed_mentions empty: a page title containing "@everyone" must not
        # ping a whole server.
        return {"content": f"**{label}**", "embeds": [embed], "allowed_mentions": {"parse": []}}
    if _kind(url) == "slack":
        title = f"<{link}|{_slack_escape(page['title'])}>" if link else _slack_escape(page["title"])
        text = f"*{label}:* {title} ({_slack_escape(project['name'])})"
        if event == "feedback" and page["summary"]:
            text += "\n>" + _slack_escape(page["summary"]).replace("\n", "\n>")
        return {"text": text}
    if _kind(url) == "teams":
        return _teams_body(key, label, page, project, link)
    if _kind(url) == "matrix":
        return _matrix_body(label, page, project, link)
    raise ValueError(_kind(url))


def _teams_body(key: str, label: str, page: dict, project: dict, link: str) -> dict:
    """A message holding one Adaptive Card, the format both Teams' Workflows
    and its older connectors accept."""
    body = [
        {"type": "TextBlock", "text": label, "weight": "Bolder", "color": _TEAMS_COLOURS[key], "spacing": "None"},
        {"type": "TextBlock", "text": page["title"], "size": "Large", "weight": "Bolder", "wrap": True},
    ]
    if page["summary"]:
        body.append({"type": "TextBlock", "text": page["summary"], "wrap": True})
    body.append({"type": "TextBlock", "text": project["name"], "isSubtle": True, "size": "Small", "wrap": True})
    card = {
        "$schema": "http://adaptivecards.io/schemas/adaptive-card.json",
        "type": "AdaptiveCard",
        "version": "1.4",
        "body": body,
    }
    if link:
        card["actions"] = [{"type": "Action.OpenUrl", "title": _label("open"), "url": link}]
    return {
        "type": "message",
        "attachments": [
            {"contentType": "application/vnd.microsoft.card.adaptive", "contentUrl": None, "content": card}
        ],
    }


def _matrix_body(label: str, page: dict, project: dict, link: str) -> dict:
    """An m.notice -- the message type meant for bots, which clients do not
    treat as a person talking -- with an HTML version for clients that show
    it. The same body suits a Hookshot generic webhook, which reads `text`
    and `html`."""
    title, name = page["title"], project["name"]
    plain = f"{label}: {title} ({name})" + (f" {link}" if link else "")
    linked = f'<a href="{_html(link)}">{_html(title)}</a>' if link else _html(title)
    html = f"<b>{_html(label)}:</b> {linked} ({_html(name)})"
    if page["summary"]:
        plain += "\n" + page["summary"]
        html += f"<br>{_html(page['summary'])}"
    return {
        "msgtype": "m.notice",
        "body": plain,
        "format": "org.matrix.custom.html",
        "formatted_body": html,
        "text": plain,
        "html": html,
    }


def _html(text: str) -> str:
    return (
        text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")
    )


def _slack_escape(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


# ---- Delivery ----


def _matrix_request(address: str, headers: dict) -> tuple[str, str]:
    """(method, address) for Matrix's client-server API: a PUT to
    .../send/m.room.message/<transaction id>. The transaction id is made
    once per delivery, so the retry below cannot post the message twice.
    An access token in the query (`?access_token=`, the form a room's
    address is easiest to paste in) moves into the Authorization header,
    where the spec wants it."""
    parts = urlsplit(address)
    query = parse_qsl(parts.query, keep_blank_values=True)
    token = next((v for k, v in query if k == "access_token"), "")
    if token:
        headers["Authorization"] = f"Bearer {token}"
        query = [(k, v) for k, v in query if k != "access_token"]
    path = parts.path.rstrip("/")
    if path.endswith("/send/m.room.message"):
        path += "/" + uuid.uuid4().hex
    elif path.endswith("/send"):
        path += "/m.room.message/" + uuid.uuid4().hex
    return "PUT", urlunsplit((parts.scheme, parts.netloc, path, urlencode(query), ""))


def _request_for(url: str, event: str, data: dict) -> tuple[str, str, bytes, dict]:
    kind, address = _target(url)
    body = json.dumps(build_body(url, event, data), ensure_ascii=False).encode("utf-8")
    headers = {"Content-Type": "application/json", "User-Agent": "DocuWaves-Webhook"}
    method = "POST"
    if kind == "json":
        headers["X-DocuWaves-Event"] = event
        if settings.webhook_secret:
            headers["X-DocuWaves-Signature"] = "sha256=" + sign(body)
    if kind == "matrix" and "/_matrix/client/" in address:
        method, address = _matrix_request(address, headers)
    return method, address, body, headers


def _attempt(prepared: tuple[str, str, bytes, dict]) -> tuple[int, str]:
    """(state, what came back) of one try."""
    method, address, body, headers = prepared
    try:
        response = requests.request(method, address, data=body, headers=headers, timeout=_TIMEOUT_SECONDS)
    except requests.RequestException as exc:
        # The kind of error only: its text repeats the address, which is the secret.
        return _WAITING, type(exc).__name__
    code = response.status_code
    if code < 400:
        return _OK, str(code)
    return (_WAITING if code >= 500 or code in _RETRYABLE else _FAILED), str(code)


def _deliver(url: str, event: str, data: dict) -> None:
    # Made once, so that every attempt sends the same bytes: the same
    # signature, and for Matrix the same transaction id.
    prepared = _request_for(url, event, data)
    subject = (data.get("page") or {}).get("title") or (data.get("search") or {}).get("query") or ""
    _try(url, event, subject, prepared, 1, None)


def _try(url: str, event: str, subject: str, prepared: tuple, attempt: int, entry: int | None) -> None:
    state, answer = _attempt(prepared)
    if state == _WAITING and attempt > len(RETRY_DELAYS):
        state = _FAILED
    if state == _FAILED:
        log.warning("Webhook %s failed for %s after %d attempt(s): %s", _redacted(url), event, attempt, answer)
    entry = _write_down(entry, url, event, subject, state, attempt, answer)
    if state == _WAITING:
        _later(RETRY_DELAYS[attempt - 1], _try, url, event, subject, prepared, attempt + 1, entry)


def _later(seconds: float, task, *args) -> None:
    """A timer rather than a sleep: a worker that sleeps for an hour is a
    worker no other message gets."""
    timer = threading.Timer(seconds, lambda: _pool.submit(task, *args))
    timer.daemon = True
    timer.start()


# ---- The list under Settings ----


def _write_down(
    entry: int | None, url: str, event: str, subject: str, state: int, attempts: int, answer: str
) -> int | None:
    """The delivery's one line. Never raises: the message has gone out."""
    p = "%s" if db.is_postgres() else "?"
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    try:
        with db.get_connection() as conn:
            if entry is not None:
                conn.execute(
                    f"UPDATE webhook_log SET at = {p}, ok = {p}, attempts = {p}, answer = {p} WHERE id = {p}",
                    (now, state, attempts, answer, entry),
                )
                return entry
            row = conn.execute(
                "INSERT INTO webhook_log (at, target, event, subject, ok, attempts, answer) "
                f"VALUES ({p}, {p}, {p}, {p}, {p}, {p}, {p}) RETURNING id",
                (now, _redacted(url), event, subject[:200], state, attempts, answer),
            ).fetchone()
            conn.execute(f"DELETE FROM webhook_log WHERE id <= {p}", (row[0] - LOG_ENTRIES,))
            return int(row[0])
    except Exception:  # noqa: BLE001
        log.exception("A webhook delivery could not be written down")
        return entry


def deliveries(limit: int = 50) -> list[dict]:
    """Newest first. `state` is ok, waiting (another attempt is coming) or
    failed. A retry that was waiting when the process ended never comes."""
    with db.get_connection() as conn:
        rows = conn.execute(
            "SELECT id, at, target, event, subject, ok, attempts, answer FROM webhook_log "
            f"ORDER BY id DESC LIMIT {max(1, min(int(limit), LOG_ENTRIES))}"
        ).fetchall()
    states = {_OK: "ok", _WAITING: "waiting", _FAILED: "failed"}
    return [
        {
            "id": r[0], "at": r[1], "target": r[2], "event": r[3], "subject": r[4],
            "state": "failed" if r[5] == _WAITING and r[1] < _STARTED else states[r[5]],
            "attempts": r[6], "answer": r[7],
        }
        for r in rows
    ]


def targets() -> list[dict]:
    """The configured addresses as an administrator may see them: the host,
    never the path that is the secret."""
    found = []
    for url in settings.webhook_urls:
        wish = _wish(url)
        found.append({
            "host": _redacted(url),
            "format": _kind(url),
            "events": [e for e in EVENTS if e in (wish["events"] or settings.webhook_events)],
            "projects": sorted(wish["projects"]),
        })
    return found


def test(index: int) -> dict:
    """One message now, one attempt, and what came back."""
    url = settings.webhook_urls[index]
    data = {
        "event": "test",
        "occurred_at": datetime.now(timezone.utc).isoformat(),
        "page": {"title": "DocuWaves", "slug": "", "language": "", "version": "", "summary": "", "url": ""},
        "project": {"name": _site_name(), "slug": ""},
        "admin_url": _admin_url(),
    }
    state, answer = _attempt(_request_for(url, "test", data))
    _write_down(None, url, "test", "", _OK if state == _OK else _FAILED, 1, answer)
    return {"ok": state == _OK, "answer": answer}


def sign(body: bytes) -> str:
    """HMAC-SHA256 of the exact bytes sent, hex. A receiver recomputes it
    with the shared WEBHOOK_SECRET to know the message is really from here."""
    return hmac.new(settings.webhook_secret.encode("utf-8"), body, hashlib.sha256).hexdigest()


def _redacted(url: str) -> str:
    """The host only: the path of a Discord, Slack or Teams webhook IS its
    secret (and a Matrix address may carry a token), and logs get pasted
    into issue threads."""
    return url.split("://", 1)[-1].split("/", 1)[0]
