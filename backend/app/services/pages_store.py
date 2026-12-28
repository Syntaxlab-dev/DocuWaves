"""Individual doc pages. Content is stored as raw Markdown text in a `.md`
file with YAML frontmatter (see content_files.py for the exact on-disk
shape) -- the backend never transforms it beyond that, rendering is a
frontend concern (see frontend/src/components/MarkdownView.tsx).

Reads (list_pages, get_page, get_page_by_slug, search) are unchanged from
the database-only version: they query the `pages` table exactly as before,
which content_sync.py keeps as a live index over the actual files. Writes
go through content_files.py + git_content_repo.py; see projects_store.py's
own docstring for the full "files are truth, DB is a rebuildable index"
reasoning, identical here.

Search is genuinely two different implementations per backend rather than
one shared query, because SQLite and Postgres have unrelated full-text
mechanisms:
- SQLite: the pages_fts FTS5 virtual table (see db.py), queried with a
  MATCH expression built from the user's search terms, each term quoted as
  its own FTS5 string literal (`"term"`) so punctuation inside a term can't
  break FTS5's own query-syntax parser -- terms are OR'd together, ranked
  by FTS5's built-in bm25().
- Postgres: to_tsvector('simple', title || ' ' || content) computed live
  in the query (no materialized tsvector column/trigger -- simpler, and
  fast enough at the row counts a self-hosted docs tool actually holds)
  matched against to_tsquery('simple', %s) built from
  word characters only (so user input can't carry tsquery syntax), passed
  as a parameterized value. Both backends match terms as PREFIXES, so a
  half-typed word finds the page (see search_query.py,
  which also reads the phrases and commands somebody may type).
'simple' text search config on the Postgres side deliberately skips
English-specific stemming, matching FTS5's own non-stemming default --
keeps search behavior close to identical between the two backends.

A page also exists once per documentation VERSION: a frozen version holds
its own full copy of every page, so (version, slug, language) is what
identifies a row. `version` is '' for a project with no `_versions.yml`,
which keeps such a project's queries exactly the ones they were. Reads take
the version being served; writes take the version from the page's own row
and refuse a frozen one (content_versions.ensure_writable) -- frozen means
frozen, and correcting an old page is a file edit in the content repo.

A page exists once PER LANGUAGE: one row per `<slug>.<lang>.md` file, all
sharing the slug (see content_files.py). Every reader-facing function here
therefore takes the language being served and answers with one row per
slug -- the requested language's row when there is one, otherwise the best
other one there is (see _priority), flagged as `fallback` so the UI can say
so rather than pretending the page is translated. Nothing 404s over a
missing translation. On an instance with no `languages:` configured every
row's language is '', requested == default == '', and each of these
functions reduces to exactly the query it ran before.
"""

import json
import threading
import hashlib
from datetime import datetime, timezone

from app.services import (
    anchors,
    categories_store,
    content_files,
    content_sync,
    content_versions,
    db,
    git_content_repo,
    page_notes,
    page_views,
    page_redirects,
    preview_links_store,
    scheduled_publish,
    projects_store,
    prose,
    search_query,
    site_languages,
    snippets,
    webhooks,
)

_COLUMNS = (
    "id, project_id, category_id, title, slug, language, markdown_content, sort_order, published, "
    "created_at, updated_at, version, reviewed_by, reviewed_at, review_status, has_pending, meta"
)

_NAV_COLUMNS = "id, category_id, title, slug, language, sort_order, meta"

# A reviewer's name is a person's name, not a paragraph. Long enough for
# "Dr. Maria Fernanda Gonzalez-Weber", short enough that nobody can quietly
# put a sentence of their own into the footer of every page.
_REVIEWER_MAX_LENGTH = 80


def _row_to_dict(row) -> dict:
    return {
        "id": row[0],
        "project_id": row[1],
        "category_id": row[2],
        "title": row[3],
        "slug": row[4],
        "language": row[5],
        "markdown_content": row[6],
        "sort_order": row[7],
        "published": bool(row[8]),
        "created_at": row[9],
        "updated_at": row[10],
        "version": row[11],
        # The review note, "" when there is none. Both halves travel
        # together everywhere: a name without a date says nothing.
        "reviewed_by": row[12],
        "reviewed_at": row[13],
        # The review workflow (services/page_review.py): '' | pending |
        # changes_requested, and whether changes wait for approval.
        "review_status": row[14],
        "has_pending": bool(row[15]),
        # The optional properties (content_files.page_meta); {} for most.
        "meta": _parse_meta(row[16]),
    }


def _parse_meta(raw: str) -> dict:
    return json.loads(raw) if raw else {}


def _language_pair(language: str | None) -> tuple[str, str]:
    """(requested, default). `None` means "whatever the default is", which
    is what an unprefixed URL and every single-language install resolve
    to."""
    default = site_languages.default_language()
    return ((language or default), default)


def _priority(language: str | None) -> list[str]:
    """Which language to serve a reader of `language`, best first: their
    own, then the site's default, then whatever else the page exists in, in
    the order _site.yml lists them.

    The tail matters. A page that exists only in English is still a page a
    German reader can reach -- from a link, from search in English, or by
    switching language while reading it. Stopping the chain at the default
    language would 404 them at exactly that moment, which is the dead end
    this whole feature is supposed not to have. So the chain never runs out
    while any version of the page exists, and everything below the reader's
    own language is flagged `fallback` and says so on the page.

    On a single-language instance this is [""] -- every row, one language,
    no fallback anywhere."""
    requested, default = _language_pair(language)
    order = [requested]
    for code in [default, *site_languages.languages()]:
        if code not in order:
            order.append(code)
    return order


def _pick_one_per_slug(rows: list[dict], priority: list[str]) -> list[dict]:
    """Collapses per-language rows to one entry per slug: the best language
    available for this reader, by `priority`. The chosen entry carries
    `fallback` so a caller can mark a page that is only readable in another
    language -- dropping it instead would hide a page a reader can perfectly
    well read, and showing it silently would surprise them when they open
    it.

    Done in Python rather than in SQL: the alternative is a correlated
    NOT EXISTS per row on both backends (see search() below, where the
    filter genuinely has to happen inside the query to keep ranking and
    LIMIT honest), for a list this already holds in full."""
    rank = {code: index for index, code in enumerate(priority)}
    worst = len(priority)
    by_slug: dict[str, dict] = {}
    for row in rows:
        current = by_slug.get(row["slug"])
        if current is not None and rank.get(current["language"], worst) <= rank.get(row["language"], worst):
            continue
        by_slug[row["slug"]] = {**row, "fallback": row["language"] != priority[0]}
    # Re-sorted rather than kept in arrival order: a better-ranked row can
    # replace an earlier entry, which moves it in the dict.
    return sorted(by_slug.values(), key=lambda entry: (entry["sort_order"], entry["title"]))


def served_language(available: list[str], language: str | None = None) -> str:
    """Which of the languages a page EXISTS in a reader of `language` is
    actually served -- their own when it is there, otherwise the best other
    one (see _priority). "" when the list is empty.

    The same decision resolve_page() makes row by row, exposed for callers
    that already know which languages a page has and only need the answer:
    the sitemap, which has to say which file backs each language's URL. Kept
    here rather than re-derived there, so there is one definition of what a
    reader gets."""
    for code in _priority(language):
        if code in available:
            return code
    return available[0] if available else ""


def list_pages(category_id: int, published_only: bool = False, language: str | None = None) -> list[dict]:
    """No version parameter: a category id already belongs to exactly one
    version (categories are per version too), so its pages can only be that
    version's."""
    placeholder = "%s" if db.is_postgres() else "?"
    query = f"SELECT {_COLUMNS} FROM pages WHERE category_id = {placeholder}"
    params: tuple = (category_id,)
    if published_only:
        query += " AND published = " + ("TRUE" if db.is_postgres() else "1")
    query += " ORDER BY sort_order, title"
    with db.get_connection() as conn:
        rows = conn.execute(query, params).fetchall()
    return _pick_one_per_slug([_row_to_dict(r) for r in rows], _priority(language))


def list_all_pages(category_id: int) -> list[dict]:
    """Every language variant as its own entry, for the ADMIN page list --
    which is the one place that has to show what does and doesn't exist per
    language rather than hiding it behind a fallback."""
    placeholder = "%s" if db.is_postgres() else "?"
    with db.get_connection() as conn:
        rows = conn.execute(
            f"SELECT {_COLUMNS} FROM pages WHERE category_id = {placeholder} ORDER BY sort_order, title, language",
            (category_id,),
        ).fetchall()
    return [_row_to_dict(r) for r in rows]


def list_project_pages(
    project_id: int, published_only: bool = False, language: str | None = None, version: str = ""
) -> list[dict]:
    """Every page of one project at once, for the caller to group by
    category itself. The docs sidebar needs a project's whole tree on every
    single page view, and building it by walking list_pages() per category
    would put one round trip per category on that path.

    markdown_content is deliberately not in _NAV_COLUMNS: a navigation tree
    needs titles, and selecting every page's full body to build one would be
    by far the most expensive part of the query."""
    placeholder = "%s" if db.is_postgres() else "?"
    query = f"SELECT {_NAV_COLUMNS} FROM pages WHERE project_id = {placeholder} AND version = {placeholder}"
    params: tuple = (project_id, version)
    if published_only:
        query += " AND published = " + ("TRUE" if db.is_postgres() else "1")
    query += " ORDER BY sort_order, title"
    with db.get_connection() as conn:
        rows = conn.execute(query, params).fetchall()
    entries = [
        {
            "id": r[0], "category_id": r[1], "title": r[2], "slug": r[3], "language": r[4], "sort_order": r[5],
            "status": _parse_meta(r[6]).get("status", ""),
        }
        for r in rows
    ]
    return _pick_one_per_slug(entries, _priority(language))


def published_variants(project_id: int, version: str) -> list[dict]:
    """Every published page of ONE version of a project, one entry per
    LANGUAGE FILE rather than one per page, each carrying the slug of the
    category it lives in.

    Written for the sitemap, which needs the opposite of what every other
    listing here needs. The reader-facing lists collapse a page's
    translations to the one entry that reader gets (_pick_one_per_slug); a
    sitemap has to name every language's URL, and to say which file each of
    those URLs is actually served from, so it can give the right `lastmod`.

    One query for a whole version, joined to categories, ordered so the
    document comes out in the same order the site's own navigation does --
    at one page per row, the alternative was a query per category and then
    another per page."""
    placeholder = "%s" if db.is_postgres() else "?"
    with db.get_connection() as conn:
        rows = conn.execute(
            "SELECT p.slug, p.language, c.slug, p.meta FROM pages p JOIN categories c ON c.id = p.category_id "
            f"WHERE p.project_id = {placeholder} AND p.version = {placeholder} "
            "AND p.published = " + ("TRUE" if db.is_postgres() else "1") + " "
            "ORDER BY c.sort_order, c.slug, p.sort_order, p.slug",
            (project_id, version),
        ).fetchall()
    return [
        {"slug": r[0], "language": r[1], "category_slug": r[2], "noindex": bool(_parse_meta(r[3]).get("noindex"))}
        for r in rows
    ]


def count_published() -> int:
    """Published page files in the index, every language and version counted."""
    with db.get_connection() as conn:
        row = conn.execute(
            "SELECT COUNT(*) FROM pages WHERE published = " + ("TRUE" if db.is_postgres() else "1")
        ).fetchone()
    return row[0]


def slug_for_alias(project_id: int, alias: str, version: str = "") -> str | None:
    """The page that lists `alias` among its further names (`aliases:` in its
    frontmatter), or None. Only published pages: a draft must not announce
    itself through a redirect. The first by slug when two pages claim the
    same name, so the answer does not depend on the order of the index."""
    placeholder = "%s" if db.is_postgres() else "?"
    with db.get_connection() as conn:
        rows = conn.execute(
            f"SELECT slug, meta FROM pages WHERE project_id = {placeholder} AND version = {placeholder} "
            "AND published = " + ("TRUE" if db.is_postgres() else "1") + " AND meta <> '' ORDER BY slug",
            (project_id, version),
        ).fetchall()
    return next((r[0] for r in rows if alias in _parse_meta(r[1]).get("aliases", [])), None)


def moved_to(project: dict, slug: str, version: str = "") -> str | None:
    """Where an address no page has any more leads: the redirect a rename
    left behind (services/page_redirects.py), or the page naming it as an
    alias. Whether the reader may see the target is the caller's question."""
    return page_redirects.resolve(project["slug"], slug) or slug_for_alias(project["id"], slug, version)


def get_page(page_id: int) -> dict | None:
    placeholder = "%s" if db.is_postgres() else "?"
    with db.get_connection() as conn:
        row = conn.execute(f"SELECT {_COLUMNS} FROM pages WHERE id = {placeholder}", (page_id,)).fetchone()
    return _row_to_dict(row) if row else None


def get_page_by_slug(project_id: int, slug: str, language: str | None = None, version: str = "") -> dict | None:
    """Exactly this language's row, or None. Reader-facing callers want
    resolve_page() instead -- this one is for the write paths, which must
    never silently edit a different language's file than the one asked
    for."""
    requested, _ = _language_pair(language)
    placeholder = "%s" if db.is_postgres() else "?"
    with db.get_connection() as conn:
        row = conn.execute(
            f"SELECT {_COLUMNS} FROM pages WHERE project_id = {placeholder} AND slug = {placeholder} "
            f"AND language = {placeholder} AND version = {placeholder}",
            (project_id, slug, requested, version),
        ).fetchone()
    return _row_to_dict(row) if row else None


def resolve_page(
    project_id: int, slug: str, language: str | None = None, published_only: bool = False, version: str = ""
) -> dict | None:
    """The page to SERVE a reader of `language`: their own translation, or
    the best other one there is (see _priority), with `fallback` saying
    which happened. None only when the page exists in no language at all --
    a missing translation is never a 404, it's a notice on an otherwise
    normal page.

    published_only skips unpublished rows anywhere in the chain, which is
    what the public site wants: a half-finished English draft must not
    shadow the published German page it was translated from -- from out
    there, that page simply isn't translated yet."""
    placeholder = "%s" if db.is_postgres() else "?"
    with db.get_connection() as conn:
        rows = conn.execute(
            f"SELECT {_COLUMNS} FROM pages WHERE project_id = {placeholder} AND slug = {placeholder} "
            f"AND version = {placeholder}",
            (project_id, slug, version),
        ).fetchall()
    pages = [_row_to_dict(r) for r in rows]
    priority = _priority(language)
    for candidate_language in priority:
        for page in pages:
            if page["language"] != candidate_language:
                continue
            if published_only and not page["published"]:
                continue
            return {**page, "fallback": candidate_language != priority[0]}
    return None


def page_languages(project_id: int, slug: str, version: str = "") -> list[str]:
    """Which languages this page exists in at all -- what the admin editor's
    tab strip needs to show which translations are there and which are still
    missing."""
    placeholder = "%s" if db.is_postgres() else "?"
    with db.get_connection() as conn:
        rows = conn.execute(
            f"SELECT language FROM pages WHERE project_id = {placeholder} AND slug = {placeholder} "
            f"AND version = {placeholder} ORDER BY language",
            (project_id, slug, version),
        ).fetchall()
    return [r[0] for r in rows]


def slug_taken(project_id: int, version: str, slug: str, exclude_id: int | None = None) -> bool:
    """Any language counts: a slug identifies the page, not one translation
    of it, so a NEW page must not land on a slug some other page already
    uses in a language nobody is looking at right now.

    Scoped to ONE version, though: `installation` in v2.0 and `installation`
    in current are the same page at two points in time, in two separate
    directories -- one must not push the other's slug to `installation-2`."""
    placeholder = "%s" if db.is_postgres() else "?"
    with db.get_connection() as conn:
        if exclude_id is not None:
            row = conn.execute(
                f"SELECT 1 FROM pages WHERE project_id = {placeholder} AND version = {placeholder} "
                f"AND slug = {placeholder} AND id != {placeholder}",
                (project_id, version, slug, exclude_id),
            ).fetchone()
        else:
            row = conn.execute(
                f"SELECT 1 FROM pages WHERE project_id = {placeholder} AND version = {placeholder} "
                f"AND slug = {placeholder}",
                (project_id, version, slug),
            ).fetchone()
    return row is not None


def page_versions(project_id: int, slug: str, published_only: bool = False) -> list[str]:
    """Which versions this page slug exists in -- what the version switcher
    needs to decide between staying on this page and landing on the
    version's home, rather than sending a reader to a 404 to find out."""
    placeholder = "%s" if db.is_postgres() else "?"
    query = f"SELECT DISTINCT version FROM pages WHERE project_id = {placeholder} AND slug = {placeholder}"
    if published_only:
        query += " AND published = " + ("TRUE" if db.is_postgres() else "1")
    with db.get_connection() as conn:
        rows = conn.execute(query, (project_id, slug)).fetchall()
    return [r[0] for r in rows]


def next_order(category_id: int) -> int:
    placeholder = "%s" if db.is_postgres() else "?"
    with db.get_connection() as conn:
        row = conn.execute(
            f"SELECT COALESCE(MAX(sort_order), -1) + 1 FROM pages WHERE category_id = {placeholder}",
            (category_id,),
        ).fetchone()
    return row[0]


def create_page(
    project_id: int,
    category_id: int,
    title: str,
    slug: str,
    markdown_content: str,
    author: str,
    language: str | None = None,
) -> dict | None:
    """`language` None means the instance's default -- which is what every
    "new page" is, and the only thing a single-language install ever has.
    A TRANSLATION is this same call with the existing page's slug and the
    language being written, which is why the slug is a parameter rather than
    something derived from the title here: `installation.en.md` has to land
    on `installation`, whatever "Installation" happens to be called in
    English."""
    project = projects_store.get_project(project_id)
    category = categories_store.get_category(category_id)
    if project is None or category is None:
        return None
    # The version is the CATEGORY's, not a parameter: a page lives in a
    # category directory, so which version it belongs to is already decided
    # by the category it is being created in. A frozen one is refused here
    # rather than after the file has been written.
    version = category["version"]
    content_versions.ensure_editable(project["slug"], version)
    requested, _ = _language_pair(language)
    # A translation takes the position the page already has: order is a
    # property of the page, and a fresh MAX+1 here would put the English
    # "Installation" last in the English sidebar while the German one sits
    # first -- the same page in two places depending on the language.
    siblings = [get_page_by_slug(project_id, slug, code, version) for code in page_languages(project_id, slug, version)]
    existing_order = next((s["sort_order"] for s in siblings if s is not None), None)
    order = next_order(category_id) if existing_order is None else existing_order
    paths = content_files.write_page(
        project["slug"], category["slug"], slug, title, markdown_content, order, False, requested, version,
        # Who wrote the text -- the one person who may not approve it
        # (services/page_review.py). Recorded on every page, so switching a
        # project to "approval required" later does not open a gap.
        review={"review_changed_by": author},
    )
    git_content_repo.commit_and_push(paths, f"Add page: {title} [{requested or 'default'}]", author)
    content_sync.full_sync()
    return get_page_by_slug(project_id, slug, requested, version)


class ReviewRequiredError(Exception):
    """Publishing directly is not allowed in this project: a page goes live
    through an approval (services/page_review.py)."""


def review_required(project: dict | None) -> bool:
    return bool(project and project.get("review_required"))


def pending_version(project: dict, category: dict, page: dict) -> dict | None:
    """The proposed changes to a published page that wait for approval, or
    None. See services/page_review.py."""
    return content_files.read_pending(project["slug"], category["slug"], page["slug"], page["language"], page["version"])


def _after_edit(review: dict, author: str) -> dict:
    """The review state once `author` has changed the text: they wrote it, so
    they may not approve it -- and a submission is about the text that was
    submitted, so changing that text takes it back. A request for changes
    stays until the next submission: it is what the author is working on."""
    review = {**review, "review_changed_by": author}
    if review.get("review_status") == "pending":
        review["review_status"] = ""
    return review


class PageChangedError(Exception):
    """The page is no longer the one the editor loaded: somebody else saved it
    in between. Carries the revision it has now."""

    def __init__(self, current_revision: str):
        super().__init__("page_changed")
        self.current_revision = current_revision


def page_revision(page: dict) -> str:
    """A fingerprint of what an editor sees and saves: the title and the body.
    Sent to the editor with the page and back with a save, so the save can
    tell whether it is still writing on top of the text it was based on."""
    digest = hashlib.sha256(f"{page['title']}\n\0{page['markdown_content']}".encode("utf-8"))
    return digest.hexdigest()[:20]


# Checking the revision and writing the page happen as one step: two saves
# arriving together would otherwise both pass the check against the same old
# text and the second would still silently replace the first.
_update_lock = threading.Lock()


def update_page(
    page_id: int,
    title: str,
    slug: str,
    markdown_content: str,
    category_id: int,
    author: str,
    expected_revision: str = "",
    note: str = "",
) -> dict | None:
    """`note`: what this change is about, in the author's words. It becomes
    the commit's message and so what the page's history shows."""
    with _update_lock:
        return _update_page(page_id, title, slug, markdown_content, category_id, author, expected_revision, note)


def _update_page(
    page_id: int,
    title: str,
    slug: str,
    markdown_content: str,
    category_id: int,
    author: str,
    expected_revision: str,
    note: str,
) -> dict | None:
    current = get_page(page_id)
    if current is None:
        return None
    project = projects_store.get_project(current["project_id"])
    old_category = categories_store.get_category(current["category_id"])
    new_category = categories_store.get_category(category_id)
    if project is None or old_category is None or new_category is None:
        return None
    # What the editor shows and saves on top of: the proposed version when
    # one waits for approval, the page itself otherwise.
    pending = pending_version(project, old_category, current)
    base = {**current, **({"title": pending["title"], "markdown_content": pending["markdown_content"]} if pending else {})}
    # Blank = the caller did not say what it started from (the MCP tools, an
    # older browser tab): saved as before. Given and different = someone else
    # saved in between, and writing now would drop their change unseen.
    if expected_revision and expected_revision != page_revision(base):
        raise PageChangedError(page_revision(base))
    version = current["version"]
    content_versions.ensure_editable(project["slug"], version)
    if new_category["version"] != version:
        # The category dropdown only ever offers the page's own version's
        # categories, so this is a hand-built request: moving a page across
        # versions is not an edit, it is rewriting what a release said.
        return None

    # A slug change or a category change moves EVERY language variant of the
    # page (see content_files.relocate_page): the slug is what makes them one
    # page, so it can only change for all of them at once.
    paths = content_files.relocate_page(
        project["slug"], old_category["slug"], current["slug"], new_category["slug"], slug, version
    )
    # A rename moved the slug, and preview links name their page by slug --
    # so they move with it. Doing this from here is the one place it is not
    # a guess: this call knows the old slug and the new one are the same
    # page. Left behind instead, a link somebody sent a reviewer yesterday
    # would 404 because a typo in the title got fixed today.
    preview_links_store.repoint_page(project["slug"], current["slug"], slug, version)
    # A scheduled publication too (services/scheduled_publish.py).
    scheduled_publish.repoint_page(project["slug"], current["slug"], slug, version)
    page_notes.move((project["slug"], current["slug"], version), (project["slug"], slug, version))
    page_views.move(project["slug"], current["slug"], slug)
    # And the old address keeps working for everybody else: a permanent
    # redirect to the new one, in the same commit (services/page_redirects.py).
    paths += page_redirects.record_rename(project["slug"], current["slug"], slug)
    order = current["sort_order"] if new_category["id"] == old_category["id"] else next_order(category_id)
    # A review note is a statement about a TEXT: "this wording was checked,
    # by this person, on this day". Edit the text and the statement is no
    # longer true of what the page now says, so the note goes with it --
    # silently keeping it would leave the page publicly claiming that
    # somebody approved words they have never seen.
    #
    # Only the BODY counts. Renaming the page or moving it to another
    # category changes neither a sentence of what was reviewed nor a word of
    # what a reader reads, and dropping the note over a typo in the title
    # would train people to ignore it.
    text_changed = title != base["title"] or markdown_content != base["markdown_content"]
    if review_required(project) and current["published"]:
        # A live page in a project that needs approval: readers keep the
        # live text, the edit becomes the proposed version in _pending/
        # (services/page_review.py). The live file is still rewritten -- a
        # rename or a move changes its place and its order -- but with its
        # own text, untouched.
        paths += content_files.write_page(
            project["slug"], new_category["slug"], slug, current["title"], current["markdown_content"], order,
            True, current["language"], version,
            reviewed_by=current["reviewed_by"], reviewed_at=current["reviewed_at"],
        )
        proposal_review = (pending or {}).get("review", {})
        if text_changed:
            proposal_review = _after_edit(proposal_review, author)
        if title == current["title"] and markdown_content.strip() == current["markdown_content"].strip():
            # Edited back to exactly what is live: nothing left to approve.
            paths += content_files.delete_pending(project["slug"], new_category["slug"], slug, current["language"], version)
        elif pending is not None or text_changed:
            paths += content_files.write_pending(
                project["slug"], new_category["slug"], slug, current["language"], version,
                title, markdown_content, proposal_review,
            )
        git_content_repo.commit_and_push(paths, f"{title}: {note}" if note else f"Propose changes: {title}", author)
        content_sync.full_sync()
        return get_page_by_slug(current["project_id"], slug, current["language"], version)

    reviewed = markdown_content == current["markdown_content"]
    review = None
    if text_changed:
        live = content_files.read_page(project["slug"], new_category["slug"], slug, current["language"], version)
        review = _after_edit((live or {}).get("review", {}), author)
    paths += content_files.write_page(
        project["slug"], new_category["slug"], slug, title, markdown_content, order, current["published"],
        current["language"], version,
        reviewed_by=current["reviewed_by"] if reviewed else "",
        reviewed_at=current["reviewed_at"] if reviewed else "",
        review=review,
    )
    git_content_repo.commit_and_push(paths, f"{title}: {note}" if note else f"Update page: {title}", author)
    content_sync.full_sync()
    updated = get_page_by_slug(current["project_id"], slug, current["language"], version)
    # Readers only ever saw the published text, so only a change to THAT is
    # news -- a draft being edited, or a page merely moved to another
    # category, is not.
    if current["published"] and (title != current["title"] or markdown_content != current["markdown_content"]):
        announced = updated or {**current, "title": title, "slug": slug, "markdown_content": markdown_content}
        webhooks.notify("updated", announced, project, new_category, actor=author)
    return updated


def set_published(page_id: int, published: bool, author: str) -> dict | None:
    current = get_page(page_id)
    if current is None:
        return None
    project = projects_store.get_project(current["project_id"])
    category = categories_store.get_category(current["category_id"])
    content_versions.ensure_editable(project["slug"], current["version"])
    if published and not current["published"] and review_required(project):
        # Going live is what an approval does in this project
        # (services/page_review.py). Taking a page OFF the site is not
        # gated: withdrawing something is never the risky direction.
        raise ReviewRequiredError()
    title, markdown, review = current["title"], current["markdown_content"], None
    pending = pending_version(project, category, current) if not published else None
    paths: list[str] = []
    if pending is not None:
        # Taken off the site with changes still waiting: readers see neither
        # now, so the proposal simply becomes the draft -- one text, one
        # place, instead of a draft with a second draft hanging off it.
        title, markdown, review = pending["title"], pending["markdown_content"], pending["review"]
        paths += content_files.delete_pending(
            project["slug"], category["slug"], current["slug"], current["language"], current["version"]
        )
    # Per language: a translation that isn't finished stays a draft while
    # the language it was translated from is published.
    paths += content_files.write_page(
        project["slug"], category["slug"], current["slug"], title, markdown,
        current["sort_order"], published, current["language"], current["version"],
        reviewed_by=current["reviewed_by"] if markdown == current["markdown_content"] else "",
        reviewed_at=current["reviewed_at"] if markdown == current["markdown_content"] else "",
        review=review,
    )
    verb = "Publish" if published else "Unpublish"
    if published:
        # Published by hand before its time: the schedule has nothing left to do.
        scheduled_publish.cancel(project["slug"], current["slug"], current["language"], current["version"])
    git_content_repo.commit_and_push(paths, f"{verb} page: {current['title']}", author)
    content_sync.full_sync()
    # Only a real change of state is announced: the editor publishes after
    # every save, and "published" for each of those would be noise.
    if published != bool(current["published"]):
        webhooks.notify("published" if published else "unpublished", current, project, category, actor=author)
    return get_page(page_id)


def set_review(page_id: int, reviewed_by: str, author: str) -> dict | None:
    """Marks this page as reviewed by `reviewed_by` as of today, or -- with
    an empty `reviewed_by` -- takes the note off again.

    WHAT THIS IS NOT. It is a note in the page's frontmatter saying that a
    named person looked at this text on a named day, written by whoever was
    logged in when they pressed the button. It is not a signature, it
    establishes nothing about identity, and it carries no legal or
    regulatory weight of any kind. The only thing that makes it worth
    anything is that it is dropped the moment the text changes (see
    update_page) -- so a note on a page is at least always a note about the
    words currently on it.

    PER LANGUAGE, like `published`. A translation is a different text that a
    different person reads; the German page having been checked says nothing
    about the English one.

    The date is the instance's own (UTC), never a value from the caller. A
    review note whose date could be typed would be a review note that can
    say anything."""
    current = get_page(page_id)
    if current is None:
        return None
    project = projects_store.get_project(current["project_id"])
    category = categories_store.get_category(current["category_id"])
    if project is None or category is None:
        return None
    content_versions.ensure_editable(project["slug"], current["version"])
    name = reviewed_by.strip()[:_REVIEWER_MAX_LENGTH]
    stamp = datetime.now(timezone.utc).date().isoformat() if name else ""
    paths = content_files.write_page(
        project["slug"], category["slug"], current["slug"], current["title"], current["markdown_content"],
        current["sort_order"], current["published"], current["language"], current["version"],
        reviewed_by=name, reviewed_at=stamp,
    )
    verb = "Mark reviewed" if name else "Clear review note"
    git_content_repo.commit_and_push(paths, f"{verb}: {current['title']} [{current['language'] or 'default'}]", author)
    content_sync.full_sync()
    return get_page(page_id)


def set_meta(page_id: int, meta: dict, author: str) -> dict | None:
    """Sets some of a page's optional properties (content_files.META_KEYS):
    the ones `meta` names, a blank one being taken out of the file. Per
    language, like the text they describe. Every other key in the
    frontmatter stays.

    In a project that needs approval, the ones readers get to see are
    refused on a live page: they would be a way to
    publish words nobody approved."""
    current = get_page(page_id)
    if current is None:
        return None
    project = projects_store.get_project(current["project_id"])
    category = categories_store.get_category(current["category_id"])
    if project is None or category is None:
        return None
    content_versions.ensure_editable(project["slug"], current["version"])
    wanted = content_files.page_meta({**current["meta"], **meta})
    if wanted.get("aliases"):
        wanted["aliases"] = [a for a in wanted["aliases"] if a != current["slug"]]
    if review_required(project) and current["published"]:
        if any(wanted.get(key) != current["meta"].get(key) for key in ("description", "image", "tags", "owner")):
            raise ReviewRequiredError()
    path = content_files.page_path(
        project["slug"], category["slug"], current["slug"], current["language"], current["version"]
    )
    extra = {k: v for k, v in content_files.read_extra(path).items() if k not in content_files.META_KEYS}
    paths = content_files.write_page(
        project["slug"], category["slug"], current["slug"], current["title"], current["markdown_content"],
        current["sort_order"], current["published"], current["language"], current["version"],
        reviewed_by=current["reviewed_by"], reviewed_at=current["reviewed_at"],
        extra={**extra, **{k: v for k, v in wanted.items() if v}},
    )
    git_content_repo.commit_and_push(paths, f"Page properties: {current['title']}", author)
    content_sync.full_sync()
    return get_page(page_id)


def _write_order(project_slug: str, category_slug: str, project_id: int, slug: str, order: int, version: str) -> list[str]:
    """Writes one page's new sort_order into EVERY language variant's file.
    Order is a property of the page, not of one translation: letting the
    German and English files drift apart would give a reader who switches
    language a differently ordered sidebar and a different next/previous
    page."""
    paths: list[str] = []
    for language in page_languages(project_id, slug, version):
        variant = get_page_by_slug(project_id, slug, language, version)
        if variant is None:
            continue
        paths += content_files.write_page(
            project_slug, category_slug, slug, variant["title"], variant["markdown_content"], order,
            variant["published"], language, version,
            reviewed_by=variant["reviewed_by"], reviewed_at=variant["reviewed_at"],
        )
    return paths


def reorder_page(category_id: int, page_id: int, direction: int, author: str) -> None:
    pages = list_pages(category_id)
    index = next((i for i, pg in enumerate(pages) if pg["id"] == page_id), None)
    if index is None:
        return
    swap_index = index + direction
    if not (0 <= swap_index < len(pages)):
        return
    a, b = pages[index], pages[swap_index]
    project = projects_store.get_project(a["project_id"])
    category = categories_store.get_category(category_id)
    version = category["version"]
    content_versions.ensure_editable(project["slug"], version)
    paths = _write_order(project["slug"], category["slug"], a["project_id"], a["slug"], b["sort_order"], version)
    paths += _write_order(project["slug"], category["slug"], b["project_id"], b["slug"], a["sort_order"], version)
    git_content_repo.commit_and_push(paths, f"Reorder pages: {a['title']} / {b['title']}", author)
    content_sync.full_sync()


def set_order(category_id: int, page_ids: list[int], author: str) -> None:
    """Puts a category's pages in the order given (drag and drop in the
    admin). Any translation's id stands for its page; pages not named keep
    their place after the named ones. One commit, only what moved."""
    pages = list_pages(category_id)
    slugs: list[str] = []
    for page_id in page_ids:
        page = get_page(page_id)
        if page is None or page["category_id"] != category_id:
            raise ValueError("unknown page")
        if page["slug"] not in slugs:
            slugs.append(page["slug"])
    ordered = [p for slug in slugs for p in pages if p["slug"] == slug] + [p for p in pages if p["slug"] not in slugs]
    if not ordered:
        return
    project = projects_store.get_project(ordered[0]["project_id"])
    category = categories_store.get_category(category_id)
    version = category["version"]
    content_versions.ensure_editable(project["slug"], version)
    paths: list[str] = []
    for position, page in enumerate(ordered):
        if page["sort_order"] != position:
            paths += _write_order(project["slug"], category["slug"], page["project_id"], page["slug"], position, version)
    if paths:
        git_content_repo.commit_and_push(paths, f"Reorder pages ({category['name']})", author)
        content_sync.full_sync()


def delete_page(page_id: int, author: str) -> None:
    """Removes the page, translations included -- one page, one delete (see
    content_files.delete_page). Removing a single translation and keeping
    the rest is a file deletion in the content repo; offering it as a button
    next to the whole-page delete would be two very similar controls with
    very different consequences."""
    current = get_page(page_id)
    if current is None:
        return
    project = projects_store.get_project(current["project_id"])
    category = categories_store.get_category(current["category_id"])
    content_versions.ensure_editable(project["slug"], current["version"])
    paths = content_files.delete_page(project["slug"], category["slug"], current["slug"], current["version"])
    if paths:
        # Any preview link to this page goes with it. The links name the page
        # by slug (ids are reassigned by a reindex), so leaving them behind
        # would mean a slug somebody reuses later inherits a live link to the
        # page they just created.
        preview_links_store.revoke_for_page(project["slug"], current["slug"], current["version"])
        scheduled_publish.forget_page(project["slug"], current["slug"], current["version"])
        page_notes.forget_page(project["slug"], current["slug"], current["version"])
        git_content_repo.commit_and_push(paths, f"Remove page: {current['title']}", author)
        content_sync.full_sync()
        if current["published"]:
            webhooks.notify("unpublished", current, project, category, actor=author)


# ---- Change history ----
#
# Every page is a file in a git repository and every save is a commit, so a
# complete, attributed history already exists -- these functions only make it
# visible. They are the join between the index (which knows what a page id
# means) and git_content_repo (which knows what happened to a file); no git
# command is run here, and none of them changes anything, except restore_page,
# which is an ordinary write that happens to take its text from the past.
#
# All of this is per LANGUAGE, because a page's translations are separate
# files with separate histories: the German file's log says nothing about when
# the English one was last touched, and pretending otherwise would attribute
# somebody's edit to a text they never opened.


def _page_file(page: dict) -> tuple[dict, dict, str] | None:
    """(project row, category row, repo-relative path of this page's file), or
    None when any of the three can't be resolved -- which a caller shows as
    "nothing is known about this file", never as an error."""
    project = projects_store.get_project(page["project_id"])
    category = categories_store.get_category(page["category_id"])
    if project is None or category is None:
        return None
    path = content_files.page_repo_path(
        project["slug"], category["slug"], page["slug"], page["language"], page["version"]
    )
    return project, category, path


def last_updated(project_slug: str, category_slug: str, page: dict) -> str:
    """The ISO date this page's FILE last changed in the content repo, or ""
    when that isn't knowable (no content repo, no commits yet, a file git has
    never seen).

    Deliberately not the row's `updated_at`: that column belongs to the index,
    and the index gets rebuilt -- by a reindex, by a schema change, by a fresh
    clone on a new machine -- none of which is a change to the page. Telling a
    reader a page was updated on the day the container happened to restart is
    worse than telling them nothing. Git is the only place that knows when the
    content itself last moved.

    Takes the slugs the caller already holds rather than a page id, because
    every caller is already looking at the project and category rows it would
    otherwise have to query again on the path of a public page view."""
    return git_content_repo.last_modified(
        content_files.page_repo_path(project_slug, category_slug, page["slug"], page["language"], page["version"])
    )


def page_history(page_id: int, limit: int = git_content_repo.DEFAULT_HISTORY) -> dict | None:
    """This page's commits, newest first, plus enough context for the panel
    showing them to say WHICH file it is the history of -- the path names the
    language, and a page's translations each have their own.

    None only when the page id names nothing. An empty `commits` list is a
    perfectly ordinary answer: an instance with no content repo, a file that
    has never been committed, a repo with no commits at all."""
    page = get_page(page_id)
    if page is None:
        return None
    resolved = _page_file(page)
    if resolved is None:
        return None
    project, _, path = resolved
    return {
        "path": path,
        "language": page["language"],
        "version": page["version"],
        # The panel reads a frozen version's history normally and only hides
        # the restore button; the API refuses the write regardless (see
        # restore_page).
        "frozen": content_versions.is_frozen(project["slug"], page["version"]),
        "commits": git_content_repo.page_history(path, limit),
    }


def _history_entry(path: str, sha: str) -> dict | None:
    """The one commit `sha` names in THIS file's history, or None.

    Looking the sha up in the file's own history rather than handing it
    straight to git is what makes a sha from a URL safe to act on: only a
    commit that actually touched this page can be read back or restored, so no
    crafted (or simply mistaken) sha can reach another file in the repo. It
    also resolves which name the file had at that commit, which is what makes
    a version from before a rename readable at all.

    Searched to MAX_HISTORY rather than to the panel's own limit, so anything
    the panel could have listed is also restorable."""
    for entry in git_content_repo.page_history(path, git_content_repo.MAX_HISTORY):
        # Equal, or the caller passed the full sha of the abbreviation git
        # printed -- someone reading `git log` in the repo itself has the
        # long one.
        if entry["sha"] == sha or sha.startswith(entry["sha"]):
            return entry
    return None


def page_at_commit(page_id: int, sha: str) -> dict | None:
    """One version of this page: the commit's own metadata, the title and
    Markdown it held then, and the diff of what that commit changed.

    None when the page, the commit, or the file at that commit isn't there.
    The FIRST commit for a file needs no special handling -- its diff is the
    whole file as additions, and `status` is "A", which is how a caller knows
    there was no predecessor to compare against rather than having to guess
    from an empty diff."""
    page = get_page(page_id)
    if page is None:
        return None
    resolved = _page_file(page)
    if resolved is None:
        return None
    _, _, path = resolved
    entry = _history_entry(path, sha)
    if entry is None:
        return None
    text = git_content_repo.file_at(entry["path"], entry["sha"])
    if text is None:
        return None
    document = content_files.parse_page_document(text)
    return {
        **entry,
        "title": document["title"],
        "markdown_content": document["markdown_content"],
        "published": document["published"],
        "diff": git_content_repo.diff(entry["path"], entry["sha"]),
    }


def restore_page(page_id: int, sha: str, author: str) -> dict | None:
    """Writes the title and Markdown this page had at `sha` back as a NEW
    commit on top of the history. Nothing is rewritten, nothing is reverted,
    no old commit is touched: the version being replaced stays in the log
    right where it is, and undoing a restore is the same button again on the
    commit above it.

    Three things deliberately do NOT come back with the text, and each is a
    rule that already exists elsewhere in this module rather than a special
    case invented here:

    - The page's POSITION. sort_order belongs to the page across all of its
      translations (see _write_order) -- restoring one language's old position
      would give a reader who switches language a differently ordered sidebar.
    - Whether it is PUBLISHED. That is a decision about what readers should
      see right now, not text somebody wrote in the past; a restore must never
      quietly take a live page off the site.
    - Its ADDRESS. The slug is the page's URL and is shared by its
      translations, so an old title is written into the frontmatter while the
      file stays exactly where it is. An admin who wants the old title's URL
      back renames the page, which is what the title field already does.

    Subject to every rule any other write is subject to: a frozen version is
    refused before anything is read or written (with its usual message), and
    the write goes through the same content_files -> commit -> push -> reindex
    path as a save from the editor."""
    current = get_page(page_id)
    if current is None:
        return None
    project = projects_store.get_project(current["project_id"])
    category = categories_store.get_category(current["category_id"])
    if project is None or category is None:
        return None
    # Before the history is even read: a frozen version answers with the
    # frozen message, not with a restore that turns out to be refused later.
    content_versions.ensure_editable(project["slug"], current["version"])

    version = page_at_commit(page_id, sha)
    if version is None:
        return None

    # A version whose frontmatter has no title at all (hand-written in the
    # repo, say) keeps the page's current one rather than blanking it -- a
    # title is structural, and the editor's own save would reject an empty one.
    title = version["title"] or current["title"]
    # No review note carried over: this call replaces the body with an older
    # one, which is exactly the case update_page() drops the note for. The
    # restored text may well be text that was once reviewed, but not
    # necessarily by this note's author and not on this note's date.
    if review_required(project) and current["published"]:
        # Like any other edit of a live page here: proposed, not published
        # (services/page_review.py).
        pending = pending_version(project, category, current)
        paths = content_files.write_pending(
            project["slug"], category["slug"], current["slug"], current["language"], current["version"],
            title, version["markdown_content"], _after_edit((pending or {}).get("review", {}), author),
        )
    else:
        live = content_files.read_page(
            project["slug"], category["slug"], current["slug"], current["language"], current["version"]
        )
        paths = content_files.write_page(
            project["slug"], category["slug"], current["slug"], title, version["markdown_content"],
            current["sort_order"], current["published"], current["language"], current["version"],
            review=_after_edit((live or {}).get("review", {}), author),
        )
    message = (
        f"Restore page: {title} [{current['language'] or 'default'}] to {version['sha']}"
        f"\n\nThe content of commit {version['sha']} (\"{version['subject']}\") written back as a new commit. "
        f"Nothing was removed from the history: that commit, and every commit since, are still there."
    )
    git_content_repo.commit_and_push(paths, message, author)
    content_sync.full_sync()
    return get_page_by_slug(current["project_id"], current["slug"], current["language"], current["version"])


# Language filter for search, shared by both backends' queries below (only
# the placeholder and the boolean literal differ).
#
# A row survives only if this page has no published version in a language
# the reader would rather have -- so searching in English returns the
# English page, never the English page AND its German original as if they
# were two results, and returns the German one only when there is no
# English version to prefer. Which is exactly the set the sidebar shows.
#
# "would rather have" is _priority()'s order, encoded as a CASE that turns
# a language code into a rank; comparing two ranks then expresses the whole
# chain in one correlated NOT EXISTS. This has to happen inside the query
# rather than in a pass over the results (which is how the nav lists do it,
# where the caller holds every row anyway) because ranking and LIMIT happen
# in the database: filtering afterwards would quietly return fewer than
# `limit` hits, or none at all.
_LANGUAGE_FILTER = """
              AND NOT EXISTS (
                    SELECT 1 FROM pages t
                    WHERE t.project_id = p.project_id AND t.slug = p.slug AND t.published = {true}
                      AND {rank_t} < {rank_p}
              )
"""


def _rank_case(column: str, priority: list[str], placeholder: str) -> str:
    """`CASE <column> WHEN ? THEN 0 WHEN ? THEN 1 ... ELSE n END` -- the
    language codes stay parameterized (they reach here from a URL)."""
    whens = " ".join(f"WHEN {placeholder} THEN {index}" for index in range(len(priority)))
    return f"CASE {column} {whens} ELSE {len(priority)} END"


def _language_filter(priority: list[str], placeholder: str, true_literal: str) -> str:
    return _LANGUAGE_FILTER.format(
        true=true_literal,
        rank_t=_rank_case("t.language", priority, placeholder),
        rank_p=_rank_case("p.language", priority, placeholder),
    )


# Which (project, version) pairs a search may return rows from -- the whole
# version scoping, in one WHERE clause.
#
# A reader inside a version is searching THAT version: the results they can
# act on are the ones in the docs in front of them, and a hit in a release
# they aren't reading would send them out of it without saying so. A reader
# who is not inside any version (the home page, the search page itself)
# searches each project's DEFAULT version -- one hit per page, rather than
# the same paragraph three times because three releases documented it.
#
# Expressed as OR'd pairs rather than a row-value IN: a project's default
# version comes from its own `_versions.yml`, so this is a handful of
# literal pairs either way, and OR'd equalities work identically on both
# backends. Like _LANGUAGE_FILTER, it has to be inside the query, because
# ranking and LIMIT happen in the database.
def _version_filter(pairs: list[tuple[int, str]], placeholder: str) -> str:
    clauses = " OR ".join(f"(p.project_id = {placeholder} AND p.version = {placeholder})" for _ in pairs)
    return f"              AND ({clauses})\n"


def _default_version_pairs() -> list[tuple[int, str]]:
    """(project id, that project's default version) for every project -- ''
    for the unversioned ones, which is exactly the version their rows carry,
    so an instance where nothing is versioned gets `p.version = ''` for
    every project and searches precisely the set it always searched."""
    with db.get_connection() as conn:
        rows = conn.execute("SELECT id, slug FROM projects").fetchall()
    return [(row[0], content_versions.default_version(row[1])) for row in rows]


#: How many candidates the rules of search_query.Query.matches() are checked
#: on. Past this a page is so far down the ranking that nobody gets there.
_MAX_CANDIDATES = 1000


def search(
    query: str,
    limit: int = 20,
    language: str | None = None,
    project_id: int | None = None,
    version: str | None = None,
    include_private: bool = False,
    offset: int = 0,
    plain: bool = False,
) -> list[dict]:
    """Published pages only, in ONE language (see _LANGUAGE_FILTER) and in
    ONE version per project (see _version_filter): the version being read
    when `project_id`/`version` name one, each project's default version
    otherwise. Each result also carries its project/category name+slug so
    the UI can show where a hit lives, and `language` + `fallback` so it can
    link to the right URL and mark a hit that isn't in the language the
    reader searched in.

    The full-text index itself is not per-language and doesn't need to be:
    it indexes each row's own title and body, and each row IS one language's
    text, so a German page only ever matches German words. What the language
    dimension changes is WHICH rows are eligible, which is a plain WHERE on
    `pages` alongside the published filter -- no second index, and no
    stemming configuration to get wrong per language (both backends already
    search unstemmed, see this module's docstring).

    Phrases, `-word`, `title:`, `tag:` and `code:` are services/search_query.py's;
    `plain` switches them off."""
    parsed = search_query.parse(query, plain)
    # Private projects (services/visibility.py) only when the caller says so
    # -- the default is the safe one, so a new caller that forgets the flag
    # misses results rather than leaking them.
    private_filter = "" if include_private else "AND pr.private = 0"
    priority = _priority(language)
    if not parsed.needles:
        if not parsed.tags:
            return []
        # Only a tag: every page has the same claim, so by title.
        rows = sorted(search_pool(language, project_id, version, include_private), key=lambda r: r[1].casefold())
        rows = [r for r in rows if parsed.matches(r[1], r[3] or "", r[12])]
        return [_result(r, priority, []) for r in rows[offset : offset + limit]]
    # The two rank CASEs in the filter take the priority list once each, in
    # the order they appear in the SQL text (t's, then p's).
    language_params = (*priority, *priority)

    pairs = [(project_id, version or "")] if project_id is not None and version is not None else _default_version_pairs()
    if not pairs:
        return []  # no projects at all -- nothing could match anyway
    version_params = tuple(value for pair in pairs for value in pair)
    candidates = _MAX_CANDIDATES if parsed.filtered else limit + offset

    if db.is_postgres():
        pg_query = search_query.tsquery(parsed)
        if pg_query is None:
            return []
        # A word in the title says what the page is ABOUT, so it weighs more
        # than one in the text (ts_rank: A = 1.0, D = 0.1).
        sql = f"""
            SELECT {_SEARCH_COLUMNS}
            FROM pages p
            JOIN projects pr ON pr.id = p.project_id
            JOIN categories c ON c.id = p.category_id
            WHERE p.published = TRUE {private_filter}
              AND to_tsvector('simple', p.title || ' ' || p.markdown_content) @@ to_tsquery('simple', %s)
              {_language_filter(priority, "%s", "TRUE")}
{_version_filter(pairs, "%s")}
            ORDER BY ts_rank(
                setweight(to_tsvector('simple', p.title), 'A') || to_tsvector('simple', p.markdown_content),
                to_tsquery('simple', %s)
            ) DESC, p.id
            LIMIT %s
        """
        with db.get_connection() as conn:
            rows = conn.execute(sql, (pg_query, *language_params, *version_params, pg_query, candidates)).fetchall()
    else:
        fts_query = search_query.fts5(parsed)
        if fts_query is None:
            return []
        # The same weight for the title here: bm25() takes one per column.
        sql = f"""
            SELECT {_SEARCH_COLUMNS}
            FROM pages_fts
            JOIN pages p ON p.id = pages_fts.rowid
            JOIN projects pr ON pr.id = p.project_id
            JOIN categories c ON c.id = p.category_id
            WHERE pages_fts MATCH ? AND p.published = 1 {private_filter}
              {_language_filter(priority, "?", "1")}
{_version_filter(pairs, "?")}
            ORDER BY bm25(pages_fts, 10.0, 1.0), p.id
            LIMIT ?
        """
        with db.get_connection() as conn:
            rows = conn.execute(sql, (fts_query, *language_params, *version_params, candidates)).fetchall()

    if parsed.filtered:
        rows = [r for r in rows if parsed.matches(r[1], r[3] or "", r[12])]
    # The words to build each snippet around, worked out once for the whole
    # result set rather than per row.
    terms = parsed.highlight()
    return [_result(r, priority, terms) for r in rows[offset : offset + limit]]


def pages_as_results(page_ids: list[int], language: str | None, terms: list[str], include_private: bool) -> list[dict]:
    """These pages in the shape of search hits, in this order (the pinned
    ones of services/site_search.py). A private or unpublished one is left
    out by the same rule as in search()."""
    placeholder, true_literal = ("%s", "TRUE") if db.is_postgres() else ("?", "1")
    private_filter = "" if include_private else "AND pr.private = 0"
    found = {}
    with db.get_connection() as conn:
        for page_id in page_ids:
            row = conn.execute(
                f"SELECT {_SEARCH_COLUMNS} FROM pages p JOIN projects pr ON pr.id = p.project_id "
                f"JOIN categories c ON c.id = p.category_id "
                f"WHERE p.id = {placeholder} AND p.published = {true_literal} {private_filter}",
                (page_id,),
            ).fetchone()
            if row is not None:
                found[page_id] = _result(row, _priority(language), terms)
    return [found[i] for i in page_ids if i in found]


def _best_section(markdown: str, title: str, terms: list[str]) -> tuple[str, str, str]:
    """(anchor, heading, text) of the section that says most of the words, so
    a hit can lead there. Empty strings when that is the top of the page:
    the opening says as much, or the title already names it all."""
    if not terms or all(term in title.lower() for term in terms):
        return "", "", ""
    lines = markdown.split("\n")
    marks = anchors.anchors(markdown)
    if not marks:
        return "", "", ""

    def score(text: str) -> int:
        lowered = text.lower()
        return sum(1 for term in terms if term in lowered)

    best, best_score = ("", "", ""), score("\n".join(lines[: marks[0][0]]))
    for index, (line, anchor, heading) in enumerate(marks):
        end = marks[index + 1][0] if index + 1 < len(marks) else len(lines)
        text = "\n".join(lines[line:end])
        # A word in the heading breaks a tie against a mention further up.
        points = score(text) + (0.5 if score(heading) else 0)
        if points > best_score:
            best, best_score = (anchor, heading, text), points
    return best


def _result(r, priority: list[str], terms) -> dict:
    """One search hit from a row of _SEARCH_COLUMNS."""
    body = snippets.resolve(r[3] or "", r[5], r[11], r[8])
    anchor, section, section_text = _best_section(body, r[1], terms)
    return {
        "page_id": r[0],
        "title": r[1],
        "page_slug": r[2],
        # A window around where the reader's words actually appear,
        # as prose. It used to be the page's first 220 characters,
        # which for a documentation page is its opening sentence --
        # the same text for every hit in that page, and no evidence
        # of why it matched.
        "snippet": prose.snippet(prose.to_prose(section_text or body), terms),
        # The section of that window, for a link straight to it.
        "anchor": anchor,
        "section": section,
        # The project/category names come out of the same rows the
        # tiles and the sidebar use, so a hit is labelled with the
        # names the reader has been seeing, not the default
        # language's.
        "project_name": site_languages.pick(r[4], site_languages.parse_i18n(r[9]), priority[0]),
        "project_slug": r[5],
        "category_name": site_languages.pick(r[6], site_languages.parse_i18n(r[10]), priority[0]),
        "category_slug": r[7],
        "language": r[8],
        "fallback": r[8] != priority[0],
        # Which version this hit is in, so the result link lands in
        # the same docs the reader is standing in.
        "version": r[11],
    }


# The columns every search query selects, in the order _result reads them.
_SEARCH_COLUMNS = (
    "p.id, p.title, p.slug, p.markdown_content, pr.name, pr.slug, c.name, c.slug, "
    "p.language, pr.name_i18n, c.name_i18n, p.version, p.meta"
)


def search_pool(
    language: str | None = None,
    project_id: int | None = None,
    version: str | None = None,
    include_private: bool = False,
) -> list[tuple]:
    """Every page a search with these arguments may return, as raw rows of
    _SEARCH_COLUMNS -- the same published, language, version and privacy
    rules as search(), without the words. What the semantic search ranks
    by meaning (services/semantic_search.py)."""
    private_filter = "" if include_private else "AND pr.private = 0"
    priority = _priority(language)
    language_params = (*priority, *priority)
    pairs = [(project_id, version or "")] if project_id is not None and version is not None else _default_version_pairs()
    if not pairs:
        return []
    version_params = tuple(value for pair in pairs for value in pair)
    placeholder, true_literal = ("%s", "TRUE") if db.is_postgres() else ("?", "1")
    sql = f"""
        SELECT {_SEARCH_COLUMNS}
        FROM pages p
        JOIN projects pr ON pr.id = p.project_id
        JOIN categories c ON c.id = p.category_id
        WHERE p.published = {true_literal} {private_filter}
          {_language_filter(priority, placeholder, true_literal)}
{_version_filter(pairs, placeholder)}
    """
    with db.get_connection() as conn:
        return [tuple(r) for r in conn.execute(sql, (*language_params, *version_params)).fetchall()]


def result_row(row: tuple, language: str | None, query: str) -> dict:
    """A row from search_pool() as a search hit, its snippet built around
    `query`'s words when they occur in it."""
    return _result(row, _priority(language), search_query.parse(query).highlight())
