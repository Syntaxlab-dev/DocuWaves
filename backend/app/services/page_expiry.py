"""Pages with an end date: "valid until the conference", "until version 4".

`expires: 2027-01-31` in a page's frontmatter is the last day on which it is
right. From the next day on readers are told so above the text, and the quality
report lists it. With `on_expiry: unpublish` the page becomes a draft
instead -- nothing is deleted, and publishing it again is one click.

Days, not moments, and in UTC: whoever needs a page gone at nine o'clock
sharp takes it off the site at nine o'clock.
"""
import logging
from datetime import date, datetime, timezone

from app.services import content_versions, db, git_content_repo, pages_store, projects_store

log = logging.getLogger("docuwaves")

AUTHOR = "DocuWaves"


def is_working_version(project: dict, version: str) -> bool:
    return version == content_versions.writable_version(project["slug"])


def due(today: date | None = None) -> list[int]:
    """The ids of the live pages whose day has come and who asked to go.
    Working versions only: what a frozen one says is what was released."""
    day = (today or datetime.now(timezone.utc).date()).isoformat()
    p = "%s" if db.is_postgres() else "?"
    published = "TRUE" if db.is_postgres() else "1"
    found = []
    with db.get_connection() as conn:
        rows = conn.execute(
            f"SELECT id, project_id, version, meta FROM pages WHERE published = {published} AND meta LIKE {p}",
            ("%on_expiry%",),
        ).fetchall()
    for page_id, project_id, version, meta in rows:
        properties = pages_store._parse_meta(meta)
        if properties.get("on_expiry") != "unpublish" or properties.get("expires", "9999") >= day:
            continue
        project = projects_store.get_project(project_id)
        if project and is_working_version(project, version):
            found.append(page_id)
    return found


def run_due(today: date | None = None) -> int:
    done = 0
    for page_id in due(today):
        try:
            pages_store.set_published(page_id, False, AUTHOR)
            done += 1
        except (git_content_repo.GitContentError, content_versions.FrozenVersionError) as exc:
            # Tried again in a minute: a remote that is down comes back, and
            # a page another repository owns says so in the log.
            log.warning("Could not take the expired page %s off the site: %s", page_id, exc)
    return done
