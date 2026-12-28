"""How pages hang together: what is about the same thing, what links where,
and everything from A to Z.

Worked out from what authors wrote anyway -- tags, links, titles -- when a
page is opened. Nothing is stored and nothing has to be maintained: a page
that gets a tag shows up beside its siblings with the next request.
"""
import json
import re

from app.services import content_versions, link_check, pages_store, site_languages
from app.services.search_suggest import fold

MAX_RELATED = 4
MAX_BACKLINKS = 20
_WORD_RE = re.compile(r"\w{4,}")


def _tags(row: tuple) -> list[str]:
    return json.loads(row[12]).get("tags", []) if row[12] else []


def _entry(row: tuple, language: str) -> dict:
    return {
        "title": row[1],
        "page_slug": row[2],
        "project_name": site_languages.pick(row[4], site_languages.parse_i18n(row[9]), language),
        "project_slug": row[5],
        "category_name": site_languages.pick(row[6], site_languages.parse_i18n(row[10]), language),
        "category_slug": row[7],
        "language": row[8],
        "fallback": row[8] != language,
        "version": row[11],
    }


def index(language: str, project_id: int | None, version: str | None, include_private: bool) -> list[dict]:
    rows = pages_store.search_pool(language, project_id, version, include_private)
    rows.sort(key=lambda r: (fold(r[1]), r[5], r[2]))
    return [{**_entry(r, language), "tags": _tags(r)} for r in rows]


def _links(row: tuple) -> set[tuple[str, str, str]]:
    """(project, version, page) of every page this one links to. A link
    without a version means the project's default one, as in the browser."""
    found = set()
    for target in link_check.targets(row[3] or ""):
        segments = [s for s in target.split("#")[0].split("?")[0].split("/") if s]
        if not target.startswith("/p/") or len(segments) < 4 or segments[-2] != "pages":
            continue
        version = segments[2] if len(segments) == 5 else content_versions.default_version(segments[1])
        found.add((segments[1], version, segments[-1]))
    return found


def of_page(project: dict, page_slug: str, language: str, version: str, include_private: bool) -> dict:
    # The same version of this project, and the pages of all others: a link
    # from another project's docs is worth knowing about too.
    # The caller has checked that this project may be seen.
    here = pages_store.search_pool(language, project["id"], version, True)
    page = next((r for r in here if r[2] == page_slug), None)
    if page is None:
        return {"related": [], "linked_from": []}
    elsewhere = [r for r in pages_store.search_pool(language, None, None, include_private) if r[5] != project["slug"]]

    me = (project["slug"], version, page_slug)
    linked_from = [
        r for r in (*here, *elsewhere)
        # The cheap test first: this runs over every page.
        if r[0] != page[0] and f"/pages/{page_slug}" in (r[3] or "") and me in _links(r)
    ]

    my_tags = {fold(t) for t in _tags(page)}
    my_words = {fold(w) for w in _WORD_RE.findall(page[1])}
    my_links = _links(page)
    back = {r[0] for r in linked_from}
    scored = []
    for row in here:
        if row[0] == page[0]:
            continue
        words = {fold(w) for w in _WORD_RE.findall(row[1])}
        points = (
            3 * len(my_tags & {fold(t) for t in _tags(row)})
            + 2 * len(my_words & words)
            + (2 if (row[5], row[11], row[2]) in my_links else 0)
            + (1 if row[0] in back else 0)
        )
        # Being in the same category alone is no reason: the navigation
        # already shows those.
        if points >= 2:
            scored.append((-points - (0.5 if row[7] == page[7] else 0), fold(row[1]), row))
    scored.sort(key=lambda item: item[:2])
    return {
        "related": [_entry(row, language) for *_, row in scored[:MAX_RELATED]],
        "linked_from": [
            _entry(r, language) for r in sorted(linked_from, key=lambda r: fold(r[1]))[:MAX_BACKLINKS]
        ],
    }
