"""What to do about it: the diagnostics' findings as next steps.

A check that says "failed" leaves the reader with a search engine. Each
entry here is a situation this instance can recognise in itself, by an id
the admin area has a sentence for (what it means, what to do, and the page
of the documentation), the numbers that go into the sentence, and how urgent
it is. Nothing is repaired from here: every one of these is fixed in the
deployment or in the content.

Only what is worth acting on. An instance without e-mail or without a remote
is a complete instance, so neither is listed as a fault; they are `hint`s.
"""
from app.services import (
    api_tokens_store,
    content_sync,
    git_content_repo,
    maintenance,
    mailer,
    mfa_store,
    storage,
    users_store,
    webhooks,
)
from app.settings import settings

ERROR, WARNING, HINT = "error", "warning", "hint"
_LOW_SHARE = 0.1
_LOW_BYTES = 2 * 1024**3


def _disk():
    free, total = storage.disk()
    if free < _LOW_BYTES and free < total * _LOW_SHARE:
        yield "disk_low", ERROR, {"free": free}


def _repository():
    status = git_content_repo.status()
    if status.get("last_commit") is None and status.get("error"):
        yield "repo_broken", ERROR, {}
    elif status.get("has_remote") and not status.get("connected"):
        yield "remote_unreachable", ERROR, {}
    elif not status.get("has_remote"):
        yield "no_remote", HINT, {}


def _index():
    count = len(content_sync.conflicts())
    if count:
        yield "conflicts", WARNING, {"n": count}


def _address():
    if not settings.public_base_url:
        yield "no_base_url", HINT, {}
    elif settings.public_base_url.startswith("https://") and not settings.session_cookie_secure:
        yield "insecure_cookie", WARNING, {}


def _deliveries():
    recent = webhooks.deliveries(20)
    failed = [d for d in recent if d["state"] == "failed"]
    if failed:
        yield "webhooks_failing", WARNING, {"n": len(failed), "name": failed[0]["target"]}


def _tokens():
    expiring = api_tokens_store.expiring()
    if expiring:
        yield "tokens_expiring", WARNING, {"n": len(expiring), "name": expiring[0]["name"]}


def _accounts():
    admins = [u for u in users_store.list_users() if users_store.is_admin(u["role"])]
    if admins and not settings.demo_mode and not any(mfa_store.enabled(u["username"]) for u in admins):
        yield "no_second_factor", HINT, {}


def _mail():
    if not mailer.is_enabled():
        yield "no_mail", HINT, {}


def _paused():
    state = maintenance.status()
    if state["on"]:
        yield "maintenance_on", WARNING, {"name": state["by"]}


def collect() -> list[dict]:
    """Most urgent first. A check that fails says nothing rather than taking
    the others with it."""
    found = []
    for look in (_paused, _disk, _repository, _index, _deliveries, _tokens, _address, _accounts, _mail):
        try:
            found += [{"id": i, "severity": s, "values": v} for i, s, v in look()]
        except Exception:  # noqa: BLE001 -- see diagnostics._safe
            continue
    order = {ERROR: 0, WARNING: 1, HINT: 2}
    return sorted(found, key=lambda f: order[f["severity"]])
