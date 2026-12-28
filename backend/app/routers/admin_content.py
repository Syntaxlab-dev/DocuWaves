"""CRUD for projects/categories/pages -- admin-only (guarded centrally by
AuthGuardMiddleware, this router doesn't sit under /api/public/ or
/api/auth/ so every route here already requires a valid session).

Every mutating endpoint requires the content repository to be OPENABLE (see
_require_content_repo()) -- checked BEFORE any file is written, so a broken
instance never leaves an orphan file on disk that never made it into a
commit. That check used to be "is a remote configured", and refused every
write on an instance with no CONTENT_REPO_URL; there is no such instance any
more, because a repository with no remote is a repository (see
services/git_content_repo.py). GitContentError from a write's
git_content_repo call (push rejected/conflicted after the file was already
written+committed locally) surfaces as 409, everything else
content-repo-related as 400.

Writes always target the project's WRITABLE documentation version -- the
project directory itself while it has no versions, `current/` once it has
(see services/content_versions.py). A frozen version is read-only here: the
stores raise FrozenVersionError before touching a file, and main.py turns
that into a 403 with the reason spelled out, so a write can't reach a frozen
version through any route, including one the UI never offers."""

import logging
from datetime import datetime, timezone
import tempfile
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field
from starlette.background import BackgroundTask
from starlette.concurrency import run_in_threadpool

from app.services import (
    calendar_feed,
    activity,
    admin_log,
    backup,
    categories_store,
    content_assets,
    content_files,
    content_sync,
    content_versions,
    diagnostics,
    doc_chat,
    docs_sync,
    editing_presence,
    gap_drafts,
    git_content_repo,
    glossary,
    image_metadata,
    import_git,
    importer,
    link_check,
    page_feedback_store,
    page_finder,
    page_links,
    page_review,
    mentions,
    page_moves,
    page_notes,
    page_views,
    project_password,
    page_templates,
    pages_store,
    preview_links_store,
    project_access,
    projects_store,
    quality,
    repo_exposure,
    review_due,
    scheduled_publish,
    search_gaps,
    search_replace,
    search_settings,
    search_stats,
    site_branding,
    site_languages,
    site_redirects,
    snippets,
    static_export,
    team_mail,
    text_checks,
    translation_drafts,
    trash,
    update_check,
    visibility,
    writing_help,
    writing_rules,
)

log = logging.getLogger("docuwaves")

router = APIRouter(prefix="/api/admin", tags=["admin"])


def _author(request: Request) -> str:
    return request.session.get("username") or "admin"


def _clean_i18n(mapping: dict[str, str] | None) -> dict[str, str]:
    """A per-language name field as it arrived from the admin form, filtered
    to the languages this instance actually has configured -- the form can't
    offer any others, so anything else is hand-crafted and would put a
    language into the content repo that no reader here can select. Empty on
    a single-language instance, whatever was posted, which is what keeps
    every file it writes a plain `name: My Project` string."""
    configured = site_languages.languages()
    if not mapping or not configured:
        return {}
    return {code: value.strip() for code, value in mapping.items() if code in configured and value and value.strip()}


def _page_language(language: str | None) -> str:
    """The language a page write applies to. Blank means the default, which
    is what "new page" means on any instance and the only value a
    single-language one ever has; an unconfigured code is a mistake worth
    saying out loud rather than silently writing into the default
    language's file."""
    if not language:
        return site_languages.default_language()
    if language not in site_languages.languages():
        raise HTTPException(status_code=400, detail=f"'{language}' is not one of this site's configured languages.")
    return language


def _project_by_slug(project_slug: str) -> dict:
    """A project by its slug, or 404. Used by every route keyed by slug
    rather than by id -- versions and image assets, both of which are
    directories in the content repo with no database row of their own."""
    project = projects_store.get_project_by_slug(project_slug)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    return project


def _admin_version(project_slug: str, version: str | None) -> str:
    """The version an admin READ applies to. Blank means "the one being
    edited", which is the project directory itself while it is unversioned;
    an unknown one is a 404 rather than a quiet fall back, exactly as on the
    public side."""
    if not version:
        return content_versions.writable_version(project_slug)
    if version not in content_versions.version_ids(project_slug):
        raise HTTPException(status_code=404, detail="Version not found.")
    return version


def _writable_version(project_slug: str) -> str:
    """Where admin writes for this project go: '' while it is unversioned,
    `current` once it has versions. Everything the admin UI creates lands
    there; frozen versions are refused by the stores themselves."""
    return content_versions.writable_version(project_slug)


def _require_content_repo() -> None:
    """There is always a content repository -- but it still has to open. The
    call is what creates it on a first ever write (a `git init` in the data
    volume, or the clone of a configured remote), and the reasons it can
    fail are real ones an operator can act on: an unwritable volume, an
    unreachable remote, credentials that no longer work. Answering those
    here, before a single file is written, is what keeps a failed write from
    leaving a file on disk that no commit ever mentions."""
    try:
        git_content_repo.ensure_clone()
    except git_content_repo.GitContentError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# The slug rule itself lives in content_files.unique_slug(), because the MCP
# endpoint creates pages and categories too and a page an assistant writes
# has to land on the same URL a page written here would. Aliased rather than
# spelled out at each call site so this router reads exactly as it did.
_unique_slug = content_files.unique_slug


def _git_error_response(exc: git_content_repo.GitContentError) -> HTTPException:
    return HTTPException(status_code=409, detail=str(exc))


# ---- Content repo status ----


@router.get(
    "/content-repo/status",
    summary="Content repo status",
    description="What kind of content repository this instance has and what state it is in, for the admin "
    "UI's status bar. `mode` is `local` (versioned in the data volume, no remote -- the default, and a "
    "complete state rather than a broken one), `remote`, or `unrelated` (a remote is configured whose "
    "history has nothing in common with this instance's, so nothing is being pushed to it -- `error` says "
    "what to do). `connected` is strictly about a remote being reachable and is therefore false in local "
    "mode. Never raises: a problem is shown here, not thrown.",
)
def admin_content_repo_status():
    # Plus whatever the last index run had to skip. A page that simply never
    # appears is the hardest kind of problem to chase in a file-backed CMS --
    # the file is right there in the repo -- so the reason belongs somewhere
    # the operator already looks.
    #
    # `exposure`: whether the remote can be read by anybody, and how many
    # private projects that would expose (services/repo_exposure.py) -- the
    # one mistake with private projects that nothing on the website shows.
    return {
        **git_content_repo.status(),
        "conflicts": content_sync.conflicts(),
        "exposure": {**repo_exposure.check(), "private_projects": len(visibility.private_project_ids())},
    }


@router.post(
    "/content-repo/sync",
    summary="Pull the content repo and reindex",
    description="Fetches the latest commits from the content repo's remote (e.g. a community pull request "
    "that just got merged) and rebuilds the projects/categories/pages database index from what's now on "
    "disk. Safe to call any time; also runs automatically on a timer, see "
    "CONTENT_REPO_SYNC_INTERVAL_SECONDS. On a local-only instance there is no remote to fetch from and "
    "nowhere else the files could have changed, so this only reindexes -- which is why the admin UI hides "
    "the button rather than offering an action with nothing behind it.",
)
def admin_content_repo_sync():
    _require_content_repo()
    try:
        git_content_repo.sync_pull()
    except git_content_repo.GitContentError as exc:
        raise _git_error_response(exc) from exc
    content_sync.full_sync()
    return {"ok": True}


# ---- Snippets and variables ----


class ResolveIn(BaseModel):
    project_slug: str
    version: str = ""
    language: str = ""
    markdown: str


@router.post(
    "/resolve-markdown",
    summary="A page's Markdown with its snippets and variables filled in",
    description="What the editor's preview shows: the text exactly as readers will get it, with an unknown "
    "snippet shown as a warning instead of silently dropped. Writes nothing.",
)
def admin_resolve_markdown(body: ResolveIn):
    if projects_store.get_project_by_slug(body.project_slug) is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    # Both end up in a file path: only values that exist are accepted.
    if body.version and body.version not in content_versions.version_ids(body.project_slug):
        raise HTTPException(status_code=400, detail="Unknown version.")
    if body.language and body.language not in site_languages.languages():
        raise HTTPException(status_code=400, detail="Unknown language.")
    return {
        "markdown": snippets.resolve(
            body.markdown, body.project_slug, body.version, body.language, mark_missing=True
        )
    }


def _snippet_scope(project: str, version: str, *, writing: bool) -> tuple[str, str]:
    """(project_slug, version) for a snippets/variables call. "" as the
    project is the whole site. For a project, a blank version means the one
    being edited -- NOT the one readers get by default, which can be a frozen
    release -- and a write to a frozen version is refused like any other."""
    if not project:
        return "", ""
    if projects_store.get_project_by_slug(project) is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    version = _admin_version(project, version)
    if writing:
        content_versions.ensure_writable(project, version)
    return project, version


@router.get("/snippets", summary="The snippets and variables of a project version, or of the whole site")
def admin_list_snippets(project: str = "", version: str = ""):
    slug, resolved = _snippet_scope(project, version, writing=False)
    return {
        "variables": snippets.read_variables_text(slug, resolved),
        "snippets": snippets.list_snippets(slug, resolved),
        "frozen": bool(slug) and content_versions.is_frozen(slug, resolved),
    }


class VariablesIn(BaseModel):
    project: str = ""
    version: str = ""
    text: str


@router.put("/variables", summary="Replace the variables file of a project version or the site")
def admin_write_variables(body: VariablesIn, request: Request):
    _require_content_repo()
    project_access.require_write(request, body.project or None)
    slug, resolved = _snippet_scope(body.project, body.version, writing=True)
    try:
        paths = snippets.write_variables(slug, resolved, body.text)
        git_content_repo.commit_and_push(paths, "Update variables", _author(request))
    except snippets.InvalidSnippet as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except git_content_repo.GitContentError as exc:
        raise _git_error_response(exc) from exc
    return {"ok": True}


@router.get("/glossary", summary="The glossary file of a project version, or of the site")
def admin_read_glossary(project: str = "", version: str = ""):
    slug, resolved = _snippet_scope(project, version, writing=False)
    return {
        "text": glossary.read_text(slug, resolved),
        "frozen": bool(slug) and content_versions.is_frozen(slug, resolved),
    }


class GlossaryIn(BaseModel):
    project: str = ""
    version: str = ""
    text: str


@router.put("/glossary", summary="Replace the glossary file of a project version or of the site")
def admin_write_glossary(body: GlossaryIn, request: Request):
    _require_content_repo()
    project_access.require_write(request, body.project or None)
    slug, resolved = _snippet_scope(body.project, body.version, writing=True)
    try:
        paths = glossary.write_text(slug, resolved, body.text)
        git_content_repo.commit_and_push(paths, "Update glossary", _author(request))
    except glossary.InvalidGlossary as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except git_content_repo.GitContentError as exc:
        raise _git_error_response(exc) from exc
    return {"ok": True}


class RedirectIn(BaseModel):
    source: str = Field(max_length=500)
    target: str = Field(max_length=2000)


class RedirectsIn(BaseModel):
    redirects: list[RedirectIn] = Field(max_length=site_redirects.MAX_REDIRECTS)


@router.get("/redirects", summary="The site's own redirects, from old addresses to new ones")
def admin_read_redirects():
    return {"redirects": [{"source": s, "target": t} for s, t in site_redirects.read().items()]}


@router.put(
    "/redirects",
    summary="Replace the site's own redirects",
    description="`source` is a path on this site (`/old/page.html`, or `/old/*` for everything below it), "
    "`target` a path or an http(s) address. 400 names the first entry that is neither.",
)
def admin_write_redirects(body: RedirectsIn, request: Request):
    _require_content_repo()
    try:
        path = site_redirects.write([(r.source, r.target) for r in body.redirects])
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    try:
        git_content_repo.commit_and_push([path], "Update redirects", _author(request))
    except git_content_repo.GitContentError as exc:
        raise _git_error_response(exc) from exc
    return admin_read_redirects()


class PinIn(BaseModel):
    query: str = Field(max_length=200)
    pages: list[str] = Field(max_length=search_settings.MAX_PINNED_PAGES)


class SearchSettingsIn(BaseModel):
    synonyms: list[list[str]] = Field(max_length=search_settings.MAX_GROUPS)
    pins: list[PinIn] = Field(max_length=search_settings.MAX_PINS)


@router.get("/search-settings", summary="Synonyms and pinned results of the search")
def admin_read_search_settings():
    return search_settings.read()


@router.put(
    "/search-settings",
    summary="Replace the synonyms and pinned results",
    description="`synonyms`: groups of words that mean the same. `pins`: for exactly these words, these pages "
    "(`/p/guide/pages/backups`) come first. 400 names the first entry that is wrong.",
)
def admin_write_search_settings(body: SearchSettingsIn, request: Request):
    _require_content_repo()
    try:
        path = search_settings.write(body.synonyms, [(p.query, p.pages) for p in body.pins])
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    try:
        git_content_repo.commit_and_push([path], "Update search settings", _author(request))
    except git_content_repo.GitContentError as exc:
        raise _git_error_response(exc) from exc
    return search_settings.read()


@router.get(
    "/search-stats",
    summary="What readers searched for and found",
    description="The words, the language and project, how often in the last year; never who searched "
    "(services/search_stats.py). `enabled` false unless SEARCH_STATS=on.",
)
def admin_search_stats(limit: int = 50):
    return {"enabled": search_stats.is_enabled(), "searches": search_stats.top(limit), "months": search_stats.months()}


@router.delete("/search-stats", summary="Clear the search statistics")
def admin_clear_search_stats():
    return {"cleared": search_stats.clear()}


class SnippetIn(BaseModel):
    project: str = ""
    version: str = ""
    language: str = ""
    content: str


@router.put("/snippets/{name}", summary="Create or replace one snippet")
def admin_write_snippet(name: str, body: SnippetIn, request: Request):
    _require_content_repo()
    project_access.require_write(request, body.project or None)
    slug, resolved = _snippet_scope(body.project, body.version, writing=True)
    try:
        paths = snippets.write_snippet(slug, resolved, name, body.language, body.content)
        git_content_repo.commit_and_push(paths, f"Update snippet {name}", _author(request))
    except snippets.InvalidSnippet as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except git_content_repo.GitContentError as exc:
        raise _git_error_response(exc) from exc
    return {"ok": True}


@router.delete("/snippets/{name}", summary="Delete one snippet")
def admin_delete_snippet(name: str, request: Request, project: str = "", version: str = "", language: str = ""):
    _require_content_repo()
    slug, resolved = _snippet_scope(project, version, writing=True)
    try:
        paths = snippets.delete_snippet(slug, resolved, name, language)
        git_content_repo.commit_and_push(paths, f"Delete snippet {name}", _author(request))
    except snippets.InvalidSnippet as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except git_content_repo.GitContentError as exc:
        raise _git_error_response(exc) from exc
    return {"ok": True}


# ---- Projects ----


class ProjectIn(BaseModel):
    name: str
    icon: str = ""
    color: str = ""
    description: str = ""
    # The optional cover, as a path relative to `_project.yml` itself --
    # `assets/cover.png`, or `current/assets/cover.png` once the project is
    # versioned. Stored verbatim and never checked here, exactly as branding
    # stores `logo:`: a path that names nothing simply resolves to no URL on
    # the way back out (content_assets.project_cover_url), so a stale one
    # costs a missing cover rather than a rejected save. "" clears it, which
    # removes the key from the file.
    image: str = ""
    # Per-language values for the two human-readable fields, sent only by a
    # multilingual instance's form (see _clean_i18n). `name` stays the
    # default language's value and is what the slug is derived from.
    name_i18n: dict[str, str] = {}
    description_i18n: dict[str, str] = {}
    # Only signed-in accounts see a private project (services/visibility.py).
    private: bool = False
    # Making a project private while the content repo is PUBLIC hides it on
    # the website only; the files stay readable in the repo. Refused unless
    # the person saving says they know (the form asks).
    acknowledge_public_repo: bool = False
    # Nothing in the project goes live without somebody else's approval
    # (services/page_review.py).
    review_required: bool = False
    # Docs-as-code: {repo, branch, path} when the pages come from a code
    # repository (services/docs_sync.py); null = edited here.
    source: dict | None = None
    # Pages are due for a review this many days after their last review note
    # (services/review_due.py); 0 = off. Left out (an older client, the MCP
    # tools) = keep what the project has.
    review_every_days: int | None = Field(default=None, ge=0, le=3650)


def _refuse_private_on_public_repo(body: "ProjectIn", currently_private: bool = False) -> None:
    if body.private and not currently_private and not body.acknowledge_public_repo and repo_exposure.is_public():
        raise HTTPException(
            status_code=409,
            detail="public_repo: The content repository is public, so this project's files stay readable "
            "there even when the project is private on the website.",
        )


@router.get("/projects")
def admin_list_projects():
    protected = project_password.protected_slugs()
    return {"projects": [{**p, "has_password": p["slug"] in protected} for p in projects_store.list_projects()]}


class ProjectPasswordIn(BaseModel):
    password: str = Field(default="", max_length=200)


@router.put(
    "/projects/{project_id}/password",
    summary="A password that opens this private project to readers without an account",
    description="Empty removes it. Changing it closes the project again for everybody who came in with the old "
    "one (services/project_password.py). Never returned, only whether there is one.",
)
def admin_set_project_password(project_id: int, body: ProjectPasswordIn, request: Request):
    project = projects_store.get_project(project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    if body.password and not project.get("private"):
        raise HTTPException(status_code=409, detail="Only a private project can have a password.")
    if body.password and len(body.password) < project_password.MIN_LENGTH:
        raise HTTPException(
            status_code=400, detail=f"A password needs at least {project_password.MIN_LENGTH} characters."
        )
    project_password.set_password(project["slug"], body.password)
    admin_log.record(request, "project.password", project["slug"], "set" if body.password else "removed")
    return {"has_password": bool(body.password)}


@router.post("/projects")
def admin_create_project(body: ProjectIn, request: Request):
    _require_content_repo()
    _refuse_private_on_public_repo(body)
    name = body.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Name is required.")
    slug = _unique_slug(name, projects_store.slug_taken)
    try:
        project = projects_store.create_project(
            name, slug, body.icon.strip(), body.color.strip(), body.description.strip(), _author(request),
            _clean_i18n(body.name_i18n), _clean_i18n(body.description_i18n), body.image.strip(), body.private,
            body.review_required, body.source, review_every_days=body.review_every_days,
        )
    except git_content_repo.GitContentError as exc:
        raise _git_error_response(exc) from exc
    return {"id": project["id"], "slug": project["slug"]}


@router.put("/projects/{project_id}")
def admin_update_project(project_id: int, body: ProjectIn, request: Request):
    _require_content_repo()
    project = projects_store.get_project(project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    existing = projects_store.get_project(project_id)
    _refuse_private_on_public_repo(body, bool(existing and existing.get("private")))
    name = body.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Name is required.")
    slug = project["slug"] if name == project["name"] else _unique_slug(name, projects_store.slug_taken, exclude_id=project_id)
    try:
        updated = projects_store.update_project(
            project_id, name, slug, body.icon.strip(), body.color.strip(), body.description.strip(), _author(request),
            _clean_i18n(body.name_i18n), _clean_i18n(body.description_i18n), body.image.strip(), body.private,
            body.review_required, body.source, review_every_days=body.review_every_days,
        )
    except git_content_repo.GitContentError as exc:
        raise _git_error_response(exc) from exc
    # Per-project permissions are keyed by slug: they follow a rename.
    project_access.rename_project(project["slug"], updated["slug"] if updated else slug)
    quality.rename_project(project["slug"], updated["slug"] if updated else slug)
    page_notes.rename_project(project["slug"], updated["slug"] if updated else slug)
    page_views.rename_project(project["slug"], updated["slug"] if updated else slug)
    project_password.rename_project(project["slug"], updated["slug"] if updated else slug)
    # `id` too: renaming moves the file, and the reindex that follows keys
    # rows by slug -- so the row this call started from is gone and the
    # caller's id is stale. The page endpoint already answers this way; a
    # caller that keeps using the old id here silently addresses nothing.
    return {"ok": True, "id": updated["id"] if updated else project_id, "slug": updated["slug"] if updated else slug}


@router.post("/projects/{project_id}/move")
def admin_move_project(project_id: int, direction: int, request: Request):
    _require_content_repo()
    if direction not in (-1, 1):
        raise HTTPException(status_code=400, detail="direction must be -1 or 1.")
    try:
        projects_store.reorder_project(project_id, direction, _author(request))
    except git_content_repo.GitContentError as exc:
        raise _git_error_response(exc) from exc
    return {"ok": True}


@router.delete("/projects/{project_id}")
def admin_delete_project(project_id: int, request: Request):
    _require_content_repo()
    project = projects_store.get_project(project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    try:
        projects_store.delete_project(project_id, _author(request))
    except git_content_repo.GitContentError as exc:
        raise _git_error_response(exc) from exc
    project_access.forget_project(project["slug"])
    quality.forget_project(project["slug"])
    page_notes.forget_project(project["slug"])
    page_views.forget_project(project["slug"])
    project_password.forget_project(project["slug"])
    return {"ok": True}


# ---- Categories ----


class CategoryIn(BaseModel):
    name: str
    icon: str = ""
    # The optional cover, as a path relative to `_category.yml` itself --
    # `../assets/x.png`, the same one `..` a page's Markdown uses. Same
    # store-verbatim/resolve-on-read contract as ProjectIn.image above.
    image: str = ""
    name_i18n: dict[str, str] = {}
    # The slug of the category to sit under, '' for the top level. None
    # (left out) on an update keeps the current one -- see
    # categories_store.update_category.
    parent: str | None = None


@router.get(
    "/projects/{project_id}/categories",
    summary="A project's categories, in one documentation version",
    description="Defaults to the version the editor writes to (`current`, or the project itself while it has "
    "no versions). Pass `version` to browse a frozen one -- read-only, see POST /versions.",
)
def admin_list_categories(project_id: int, version: str | None = None):
    project = projects_store.get_project(project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    resolved = _admin_version(project["slug"], version)
    return {"categories": categories_store.list_categories(project_id, "", resolved)}


@router.post("/projects/{project_id}/categories")
def admin_create_category(project_id: int, body: CategoryIn, request: Request):
    _require_content_repo()
    if projects_store.get_project(project_id) is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    name = body.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Name is required.")
    project = projects_store.get_project(project_id)
    slug = _unique_slug(name, categories_store.slug_taken, project_id, _writable_version(project["slug"]))
    try:
        category = categories_store.create_category(
            project_id, name, slug, body.icon.strip(), _author(request), _clean_i18n(body.name_i18n),
            image=body.image.strip(), parent=(body.parent or "").strip(),
        )
    except categories_store.InvalidParent as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except git_content_repo.GitContentError as exc:
        raise _git_error_response(exc) from exc
    return {"id": category["id"], "slug": category["slug"]}


@router.put("/categories/{category_id}")
def admin_update_category(category_id: int, body: CategoryIn, request: Request):
    _require_content_repo()
    category = categories_store.get_category(category_id)
    if category is None:
        raise HTTPException(status_code=404, detail="Category not found.")
    name = body.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Name is required.")
    slug = (
        category["slug"]
        if name == category["name"]
        else _unique_slug(
            name, categories_store.slug_taken, category["project_id"], category["version"], exclude_id=category_id
        )
    )
    try:
        updated = categories_store.update_category(
            category_id, name, slug, body.icon.strip(), _author(request), _clean_i18n(body.name_i18n),
            body.image.strip(), None if body.parent is None else body.parent.strip(),
        )
    except categories_store.InvalidParent as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except git_content_repo.GitContentError as exc:
        raise _git_error_response(exc) from exc
    # `id` too: renaming moves the file, and the reindex that follows keys
    # rows by slug -- so the row this call started from is gone and the
    # caller's id is stale. The page endpoint already answers this way; a
    # caller that keeps using the old id here silently addresses nothing.
    return {"ok": True, "id": updated["id"] if updated else category_id, "slug": updated["slug"] if updated else slug}


class CategoryOrderIn(BaseModel):
    category_ids: list[int] = Field(min_length=1, max_length=500)


@router.post("/categories/{category_id}/siblings/order", summary="Put a category and its siblings in this order")
def admin_order_categories(category_id: int, body: CategoryOrderIn, request: Request):
    """`category_id` is one of the categories being ordered: the permission
    check (project_access) reads the project from the path."""
    _require_content_repo()
    if category_id not in body.category_ids:
        raise HTTPException(status_code=400, detail="The category must be one of those ordered.")
    try:
        categories_store.set_order(body.category_ids, _author(request))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="The categories must exist and share one parent.") from exc
    except git_content_repo.GitContentError as exc:
        raise _git_error_response(exc) from exc
    return {"ok": True}


@router.post("/categories/{category_id}/move")
def admin_move_category(category_id: int, direction: int, request: Request):
    _require_content_repo()
    if direction not in (-1, 1):
        raise HTTPException(status_code=400, detail="direction must be -1 or 1.")
    category = categories_store.get_category(category_id)
    if category is None:
        raise HTTPException(status_code=404, detail="Category not found.")
    try:
        categories_store.reorder_category(category["project_id"], category_id, direction, _author(request))
    except git_content_repo.GitContentError as exc:
        raise _git_error_response(exc) from exc
    return {"ok": True}


@router.delete("/categories/{category_id}")
def admin_delete_category(category_id: int, request: Request):
    _require_content_repo()
    if categories_store.get_category(category_id) is None:
        raise HTTPException(status_code=404, detail="Category not found.")
    try:
        categories_store.delete_category(category_id, _author(request))
    except git_content_repo.GitContentError as exc:
        raise _git_error_response(exc) from exc
    return {"ok": True}


# ---- Pages ----


class PageIn(BaseModel):
    title: str
    markdown_content: str = ""
    category_id: int
    # Which language this page IS. Blank = the site's default, which is
    # every page on a single-language instance.
    language: str = ""
    # Set only when creating a TRANSLATION of an existing page: the slug the
    # translation has to land on, because a page's translations share one
    # slug (that is what keeps a reader on the same page when they switch
    # language). Blank means "a new page", and the slug is derived from the
    # title as it always was.
    slug: str = ""
    # The `revision` the editor loaded the page with. Given, a save that
    # would overwrite a change somebody else made in the meantime is refused
    # with 409 `page_changed` instead. Blank = no check (API clients, older
    # tabs) -- the behaviour this endpoint always had.
    base_revision: str = ""
    # What this change is about, for the page's history. Blank = "Update
    # page: <title>", as always.
    note: str = Field(default="", max_length=200)


@router.get(
    "/categories/{category_id}/pages",
    summary="A category's pages, one entry per language",
    description="Unlike the public endpoints, this lists every translation as its own entry (each with its "
    "own id, `language` and published state) rather than collapsing them to one per page -- the admin UI's "
    "whole job here is showing which languages a page does and does not exist in yet.",
)
def admin_list_pages(category_id: int):
    pages = pages_store.list_all_pages(category_id)
    category = categories_store.get_category(category_id)
    project = projects_store.get_project(category["project_id"]) if category else None
    # Who touched each file last and when, from the content repo: one walk of
    # the history for the whole list (git_content_repo.last_change_map).
    changes = git_content_repo.last_change_map() if project else {}
    for page in pages:
        path = (
            content_files.page_repo_path(project["slug"], category["slug"], page["slug"], page["language"], page["version"])
            if project
            else ""
        )
        page["last_change"] = changes.get(path)
    return {"pages": pages}


# ---- Who is editing what (services/editing_presence.py) ----


class PresenceIn(BaseModel):
    tab: str
    dirty: bool = False


def _presence_key(page_id: int) -> str:
    page = pages_store.get_page(page_id)
    project = projects_store.get_project(page["project_id"]) if page else None
    if page is None or project is None:
        raise HTTPException(status_code=404, detail="Page not found.")
    return editing_presence.page_key(project["slug"], page)


def _username(request: Request) -> str:
    user = getattr(request.state, "user", None)
    return user["username"] if user else ""


@router.post(
    "/pages/{page_id}/presence",
    summary="Heartbeat: this browser tab has the page open in the editor",
    description="Sent every ~20 s by an open editor; answers with everybody ELSE who has the page open. "
    "An entry not refreshed for a minute disappears. Not a lock -- a warning.",
)
def admin_page_presence(page_id: int, body: PresenceIn, request: Request):
    if not editing_presence.valid_tab(body.tab):
        raise HTTPException(status_code=400, detail="Invalid tab id.")
    key = _presence_key(page_id)
    editing_presence.heartbeat(key, body.tab, _username(request), body.dirty)
    return {"others": editing_presence.others(key, body.tab, _username(request))}


@router.get(
    "/pages/{page_id}/presence",
    summary="Who has the page open in the editor (without announcing yourself)",
    description="For a read-only account, whose editor never sends a heartbeat but should still see who is "
    "working on the page.",
)
def admin_page_presence_read(page_id: int, request: Request, tab: str = ""):
    return {"others": editing_presence.others(_presence_key(page_id), tab, _username(request))}


@router.delete("/pages/{page_id}/presence", summary="This tab closed the editor")
def admin_page_presence_leave(page_id: int, tab: str = ""):
    # A save that renamed the page gave it another id: whoever leaves under
    # the old one has nothing left to leave, which is no error.
    if editing_presence.valid_tab(tab) and pages_store.get_page(page_id) is not None:
        editing_presence.leave(_presence_key(page_id), tab)
    return {"ok": True}


@router.get(
    "/categories/{category_id}/presence",
    summary="Which pages of a category somebody has open in the editor",
)
def admin_category_presence(category_id: int):
    category = categories_store.get_category(category_id)
    project = projects_store.get_project(category["project_id"]) if category else None
    if category is None or project is None:
        raise HTTPException(status_code=404, detail="Category not found.")
    keys = {p["id"]: editing_presence.page_key(project["slug"], p) for p in pages_store.list_all_pages(category_id)}
    return {"pages": {str(k): v for k, v in editing_presence.on_pages(keys).items()}}


@router.get("/pages/{page_id}")
def admin_get_page(page_id: int):
    page = pages_store.get_page(page_id)
    if page is None:
        raise HTTPException(status_code=404, detail="Page not found.")
    # Which languages the page exists in at all, so the editor's tab strip
    # can show the missing ones as something to create rather than leaving
    # the author to find out by clicking. Within this page's own VERSION:
    # the same slug in another version is another file, whose translations
    # say nothing about this one's.
    # The PROPOSED text when changes wait for approval -- what the editor
    # shows and the next save builds on (services/page_review.py).
    view = page_review.editor_view(page)
    return {
        **view,
        **_source_info(page),
        "revision": pages_store.page_revision(view),
        "languages": pages_store.page_languages(page["project_id"], page["slug"], page["version"]),
    }


def _source_info(page: dict) -> dict:
    """For a docs-as-code project: that the page is read-only here, and where
    to change it instead (services/docs_sync.py)."""
    project = projects_store.get_project(page["project_id"])
    source = (project or {}).get("source")
    if source is None:
        return {"synced": False, "source_edit_url": ""}
    if content_versions.is_frozen(project["slug"], page["version"]):
        # A released version is changed nowhere -- not even in the repository.
        return {"synced": True, "source_edit_url": ""}
    file = docs_sync.source_file(project["slug"], page["version"], page["slug"])
    return {"synced": True, "source_edit_url": docs_sync.edit_url(source, file)}


@router.get(
    "/projects/{project_slug}/sync",
    summary="Docs-as-code: where this project's pages come from, and the last syncs",
)
def admin_project_sync(project_slug: str):
    project = projects_store.get_project_by_slug(project_slug)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    return {"source": project["source"], "runs": docs_sync.runs(project_slug)}


@router.get(
    "/projects/{project_slug}/pages/by-slug/{page_slug}",
    summary="One page by slug, in one language, plus every language it exists in",
    description="What the editor's language tabs are built from. `page` is null when this language has no "
    "version yet -- which is not an error but the normal state of a translation nobody has written: the "
    "editor opens empty on that tab, and saving it creates `<slug>.<lang>.md` under this same slug. Keyed by "
    "slug rather than by a page id, because a page's translations share the slug and have different ids.",
)
def admin_find_page(project_slug: str, page_slug: str, language: str = "", version: str | None = None):
    project = projects_store.get_project_by_slug(project_slug)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    resolved = _admin_version(project_slug, version)
    languages = pages_store.page_languages(project["id"], page_slug, resolved)
    if not languages:
        raise HTTPException(status_code=404, detail="Page not found.")
    page = pages_store.get_page_by_slug(project["id"], page_slug, _page_language(language), resolved)
    if page is not None:
        page = page_review.editor_view(page)
        page = {**page, **_source_info(page), "revision": pages_store.page_revision(page)}
    # `frozen` so the editor can open a frozen version's page read-only and
    # say why, instead of offering a Save button that the API then refuses.
    return {"page": page, "languages": languages, "frozen": content_versions.is_frozen(project_slug, resolved)}


@router.get(
    "/page-templates",
    summary="The skeletons a new page can start from",
    description="Four structures -- a how-to, an API reference, release notes, a course module -- each with "
    "its Markdown body included, so picking one costs no second request. `language` is which language to "
    "write them in: a template becomes the body of a page, so it has to arrive in the language that page is "
    "in. Unlike every other language parameter in this router, an unconfigured code is NOT an error here -- "
    "it falls back to English. It is a hint about wording, not a decision about which file gets written, and "
    "an instance that never configured `languages:` has no code to send but still has an interface language "
    "worth taking as the guess.",
)
def admin_page_templates(language: str = ""):
    return {"templates": page_templates.list_templates(language)}


class TemplateIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    description: str = Field(default="", max_length=200)
    # The page whose text becomes the template.
    page_id: int


@router.post(
    "/page-templates",
    summary="Makes a page's text a template for new ones",
    description="Written to `content/_templates/`. A template of the same name is replaced.",
)
def admin_save_template(body: TemplateIn, request: Request):
    _require_content_repo()
    page = pages_store.get_page(body.page_id)
    if page is None:
        raise HTTPException(status_code=404, detail="Page not found.")
    name = body.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="A name is required.")
    try:
        path = page_templates.save_own(name, body.description.strip(), page["markdown_content"])
        git_content_repo.commit_and_push([path], f"Save template: {name}", _author(request))
    except git_content_repo.GitContentError as exc:
        raise _git_error_response(exc) from exc
    return {"ok": True}


@router.delete("/page-templates/{slug}", summary="Deletes one of the site's own templates")
def admin_delete_template(slug: str, request: Request):
    _require_content_repo()
    paths = page_templates.delete_own(slug)
    if not paths:
        raise HTTPException(status_code=404, detail="There is no such template.")
    try:
        git_content_repo.commit_and_push(paths, f"Delete template: {slug}", _author(request))
    except git_content_repo.GitContentError as exc:
        raise _git_error_response(exc) from exc
    return {"ok": True}


# ---- Trash (services/trash.py) ----


@router.get("/trash", summary="Deleted pages that can be brought back, newest first")
def admin_trash():
    return {"pages": trash.listing()}


class TrashIn(BaseModel):
    sha: str = Field(max_length=64)
    project_slug: str
    slug: str


@router.post(
    "/trash/restore",
    summary="Brings a deleted page back as a draft",
    description="In every language that was deleted with it. 409 `no_category` when its project has none left.",
)
def admin_restore_deleted(body: TrashIn, request: Request):
    project_access.require_write(request, body.project_slug)
    _require_content_repo()
    try:
        return trash.restore(body.sha, body.project_slug, body.slug, _author(request))
    except trash.RestoreError as exc:
        raise HTTPException(status_code=404 if str(exc) == "not_found" else 409, detail=str(exc)) from exc
    except git_content_repo.GitContentError as exc:
        raise _git_error_response(exc) from exc


@router.post("/pages")
def admin_create_page(body: PageIn, request: Request):
    _require_content_repo()
    category = categories_store.get_category(body.category_id)
    if category is None:
        raise HTTPException(status_code=404, detail="Category not found.")
    project_access.require_write(request, project_id=category["project_id"])
    title = body.title.strip()
    if not title:
        raise HTTPException(status_code=400, detail="Title is required.")
    language = _page_language(body.language)

    # The page is created in the CATEGORY's version, which is the only place
    # its file can go; the store refuses a frozen one before writing.
    version = category["version"]
    if body.slug.strip():
        # Translating an existing page: keep ITS slug, never mint a new one
        # from the translated title.
        slug = body.slug.strip()
        if pages_store.get_page_by_slug(category["project_id"], slug, language, version) is not None:
            raise HTTPException(status_code=409, detail="That page already exists in this language.")
        if not pages_store.slug_taken(category["project_id"], version, slug):
            raise HTTPException(status_code=404, detail="There is no page with that slug to translate.")
    else:
        slug = _unique_slug(title, pages_store.slug_taken, category["project_id"], version)

    try:
        page = pages_store.create_page(
            category["project_id"], body.category_id, title, slug, body.markdown_content, _author(request), language
        )
    except git_content_repo.GitContentError as exc:
        raise _git_error_response(exc) from exc
    if page is None:
        # The file was written and committed but doesn't read back as a row
        # of its own -- something about the write disagreed with the way the
        # index reads the directory. Say so, rather than raising a bare
        # TypeError on page["id"] and answering an opaque 500.
        raise HTTPException(status_code=500, detail="The page was saved but could not be read back -- check the server log.")
    return {
        "id": page["id"],
        "slug": page["slug"],
        "language": page["language"],
        "secrets": _secrets_in(body.markdown_content),
    }


def _secrets_in(markdown: str) -> list[dict]:
    """What a save tells its author at once instead of leaving it to the
    next report: a key in a page is worth nothing any more once it is out."""
    return [{"line": line, "detail": detail} for line, detail in text_checks.secrets(markdown)]


@router.put("/pages/{page_id}")
def admin_update_page(page_id: int, body: PageIn, request: Request):
    _require_content_repo()
    page = pages_store.get_page(page_id)
    if page is None:
        raise HTTPException(status_code=404, detail="Page not found.")
    category = categories_store.get_category(body.category_id)
    if category is None:
        raise HTTPException(status_code=404, detail="Category not found.")
    # Both ends: the project the page is in, and the one its category is in
    # (the same one, unless the client asks to move it somewhere else).
    project_access.require_write(request, project_id=page["project_id"])
    project_access.require_write(request, project_id=category["project_id"])
    title = body.title.strip()
    if not title:
        raise HTTPException(status_code=400, detail="Title is required.")
    # Only the DEFAULT language's title steers the slug. A page's slug is
    # shared by all of its translations, so deriving it from whichever
    # translation happens to be open would let renaming the English title
    # move the German file too -- and the URL a reader bookmarked with it.
    renamable = page["language"] == site_languages.default_language()
    slug = (
        page["slug"]
        if title == page["title"] or not renamable
        else _unique_slug(title, pages_store.slug_taken, page["project_id"], page["version"], exclude_id=page_id)
    )
    try:
        updated = pages_store.update_page(
            page_id, title, slug, body.markdown_content, body.category_id, _author(request),
            expected_revision=body.base_revision.strip(), note=" ".join(body.note.split()),
        )
    except pages_store.PageChangedError as exc:
        raise HTTPException(
            status_code=409, detail="page_changed", headers={"X-Current-Revision": exc.current_revision}
        ) from exc
    except git_content_repo.GitContentError as exc:
        raise _git_error_response(exc) from exc
    links_updated = 0
    if updated and updated["slug"] != page["slug"]:
        project = projects_store.get_project(page["project_id"])
        try:
            links_updated = page_links.follow_rename(
                project, page["version"], page["slug"], updated["slug"], _author(request)
            )
        except git_content_repo.GitContentError:
            # The rename is saved and the old address redirects: nothing is
            # broken, so this must not turn the save into a failure.
            log.warning("Could not update the links to the renamed page %s", updated["slug"], exc_info=True)
        # The page may link to itself, and then its text is another one now.
        updated = pages_store.get_page_by_slug(
            page["project_id"], updated["slug"], updated["language"], updated["version"]
        ) or updated
    # `id` as well as `slug`: renaming a page moves its file, and the reindex
    # that follows matches rows by (version, slug, language) -- so the row
    # this call started from is gone and the page now has a NEW id. A caller
    # that kept using the old one (the editor did, for the publish call it
    # makes right after saving) got a 404 on a save that had in fact
    # succeeded, and lost whatever it was trying to set.
    # The review note travels back with the save because the save may have
    # REMOVED it: editing the body drops the note (see pages_store.update_page),
    # and an editor that kept showing "reviewed by ..." after the very edit
    # that invalidated it would be showing the one thing this rule exists to
    # prevent. Returned rather than re-fetched, so the editor needs no second
    # round trip to find out what it is now looking at.
    view = page_review.editor_view(updated) if updated else None
    return {
        "ok": True,
        "id": updated["id"] if updated else page_id,
        "slug": updated["slug"] if updated else slug,
        "reviewed_by": updated["reviewed_by"] if updated else "",
        "reviewed_at": updated["reviewed_at"] if updated else "",
        # What the next save from this editor has to name as its base.
        "revision": pages_store.page_revision(view) if view else "",
        # Whether the save went live or became a proposal waiting for
        # approval, and where the review stands now.
        "review": view["review"] if view else None,
        # Pages whose links now name this page's new address.
        "links_updated": links_updated,
        "secrets": _secrets_in(body.markdown_content),
    }


@router.post(
    "/pages/{page_id}/duplicate",
    summary="A copy of the page, in every language, as a draft next to it",
)
def admin_duplicate_page(page_id: int, request: Request):
    _require_content_repo()
    try:
        page = page_moves.duplicate(page_id, _author(request))
    except git_content_repo.GitContentError as exc:
        raise _git_error_response(exc) from exc
    if page is None:
        raise HTTPException(status_code=404, detail="Page not found.")
    return {"id": page["id"], "slug": page["slug"], "language": page["language"], "title": page["title"]}


class MoveToIn(BaseModel):
    category_id: int


@router.post(
    "/pages/{page_id}/move-to",
    summary="Moves the page to a category of another project",
    description="Every language, with the images it uses. Links to it are updated and its old address leads to the "
    "new one. In a project that needs approval it arrives as a draft. 409 `pending_changes` while a proposal for "
    "the page waits for approval.",
)
def admin_move_page_to_project(page_id: int, body: MoveToIn, request: Request):
    category = categories_store.get_category(body.category_id)
    if pages_store.get_page(page_id) is None or category is None:
        raise HTTPException(status_code=404, detail="Page or category not found.")
    project_access.require_write(request, project_id=category["project_id"])
    _require_content_repo()
    try:
        return page_moves.move_to_project(page_id, body.category_id, _author(request))
    except page_moves.MoveError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except git_content_repo.GitContentError as exc:
        raise _git_error_response(exc) from exc


@router.post("/pages/{page_id}/publish")
def admin_publish_page(page_id: int, published: bool, request: Request):
    _require_content_repo()
    if pages_store.get_page(page_id) is None:
        raise HTTPException(status_code=404, detail="Page not found.")
    try:
        pages_store.set_published(page_id, published, _author(request))
    except pages_store.ReviewRequiredError as exc:
        # This project publishes through an approval: submit for review.
        raise HTTPException(status_code=409, detail="review_required") from exc
    except git_content_repo.GitContentError as exc:
        raise _git_error_response(exc) from exc
    return {"ok": True}


# ---- Internal notes (services/page_notes.py) ----


class NoteIn(BaseModel):
    text: str = Field(min_length=1, max_length=page_notes.MAX_TEXT)


def _page_place(page_id: int) -> tuple[dict, dict, tuple[str, str, str]]:
    page = pages_store.get_page(page_id)
    project = projects_store.get_project(page["project_id"]) if page else None
    if page is None or project is None:
        raise HTTPException(status_code=404, detail="Page not found.")
    return page, project, (project["slug"], page["slug"], page["version"])


@router.get("/pages/{page_id}/notes", summary="The authors' own notes on a page, never shown to readers")
def admin_page_notes(page_id: int):
    return {"notes": page_notes.listing(*_page_place(page_id)[2])}


@router.post(
    "/pages/{page_id}/notes",
    summary="Adds a note",
    description="`@name` sends that account an e-mail, if it asked for those. 409 `too_many` at the limit.",
)
def admin_add_note(page_id: int, body: NoteIn, request: Request):
    page, project, place = _page_place(page_id)
    text = body.text.strip()
    if not text:
        raise HTTPException(status_code=400, detail="A note needs a text.")
    if not page_notes.add(*place, _author(request), text):
        raise HTTPException(status_code=409, detail="too_many")
    team_mail.mentioned(text, page, project, _author(request))
    return {"notes": page_notes.listing(*place)}


@router.delete("/pages/{page_id}/notes/{note_id}", summary="Deletes a note")
def admin_delete_note(page_id: int, note_id: int):
    _, _, place = _page_place(page_id)
    if not page_notes.delete(*place, note_id):
        raise HTTPException(status_code=404, detail="Note not found.")
    return {"notes": page_notes.listing(*place)}


@router.get("/people", summary="The accounts that can be mentioned with an @")
def admin_people():
    return {"people": mentions.people()}


@router.get(
    "/calendar",
    summary="The address of your own calendar",
    description="Planned publications, expiring pages and due reviews, for any calendar program. Whoever has the "
    "address can read it; it stops working when you change your password.",
)
def admin_calendar(request: Request):
    return {"path": calendar_feed.address(_author(request))}


# ---- Bulk actions ----

_BULK_ACTIONS = ("publish", "unpublish", "move", "delete", "set")
_BULK_MAX = 200


class PageMetaIn(BaseModel):
    description: str = Field(default="", max_length=2000)
    image: str = Field(default="", max_length=500)
    noindex: bool = False
    aliases: list[str] = Field(default_factory=list, max_length=content_files.MAX_ALIASES)
    tags: list[str] = Field(default_factory=list, max_length=content_files.MAX_TAGS)
    status: str = Field(default="", max_length=20)
    owner: str = Field(default="", max_length=content_files.MAX_OWNER)
    expires: str = Field(default="", max_length=10)
    on_expiry: str = Field(default="", max_length=20)


class BulkIn(BaseModel):
    action: str
    page_ids: list[int] = Field(min_length=1, max_length=_BULK_MAX)
    # For "move": the category every page goes to.
    category_id: int | None = None
    # For "set": the properties to set, the others stay. `tags` replaces a
    # page's tags, `add_tags` adds to them.
    meta: PageMetaIn | None = None
    add_tags: list[str] = Field(default_factory=list, max_length=content_files.MAX_TAGS)


@router.post(
    "/pages/bulk",
    summary="Publish, unpublish, move, delete or label several pages at once",
    description="One commit for all of them, and one reindex. Each page is checked as it would be on its own "
    "(permissions per project, frozen versions, approval); a page that cannot be done is reported under "
    "`skipped` with the reason and the others go ahead. `move` needs `category_id` in the same project and "
    "version as the pages. `set` writes the properties in `meta` to every page, in all its languages.",
)
def admin_bulk_pages(body: BulkIn, request: Request):
    _require_content_repo()
    if body.action not in _BULK_ACTIONS:
        raise HTTPException(status_code=400, detail=f"action must be one of: {', '.join(_BULK_ACTIONS)}.")
    target = None
    if body.action == "move":
        target = categories_store.get_category(body.category_id) if body.category_id else None
        if target is None:
            raise HTTPException(status_code=404, detail="Category not found.")
        project_access.require_write(request, project_id=target["project_id"])
    pages = []
    for page_id in dict.fromkeys(body.page_ids):
        page = pages_store.get_page(page_id)
        if page is None:
            raise HTTPException(status_code=404, detail=f"Page {page_id} not found.")
        # All or nothing for permissions: a selection that reaches into a
        # project this account may not write is refused before anything runs.
        project_access.require_write(request, project_id=page["project_id"])
        pages.append(page)

    author = _author(request)
    done: list[int] = []
    skipped: list[dict] = []
    verb = {"publish": "Publish", "unpublish": "Unpublish", "move": "Move", "delete": "Delete", "set": "Set properties of"}[body.action]
    message = f"{verb} {len(pages)} page{'s' if len(pages) != 1 else ''}"
    if target is not None:
        message += f" to {target['name']}"
    try:
        with git_content_repo.batch(message, author), content_sync.deferred():
            for page in pages:
                try:
                    if body.action in ("publish", "unpublish"):
                        if bool(page["published"]) == (body.action == "publish"):
                            skipped.append({"id": page["id"], "reason": "unchanged"})
                            continue
                        pages_store.set_published(page["id"], body.action == "publish", author)
                    elif body.action == "delete":
                        pages_store.delete_page(page["id"], author)
                    elif body.action == "set":
                        changes = body.meta.model_dump(exclude_unset=True) if body.meta else {}
                        for language in pages_store.page_languages(page["project_id"], page["slug"], page["version"]):
                            variant = pages_store.get_page_by_slug(
                                page["project_id"], page["slug"], language, page["version"]
                            )
                            tags = [*variant["meta"].get("tags", []), *body.add_tags] if body.add_tags else None
                            pages_store.set_meta(variant["id"], {**changes, **({"tags": tags} if tags else {})}, author)
                    else:
                        if page["category_id"] == target["id"]:
                            skipped.append({"id": page["id"], "reason": "unchanged"})
                            continue
                        if page["project_id"] != target["project_id"] or page["version"] != target["version"]:
                            skipped.append({"id": page["id"], "reason": "other_project"})
                            continue
                        # A move changes no text. Saved with the text the editor would show
                        # -- a waiting proposal's, when there is one -- so that moving a page
                        # never replaces somebody's proposed changes with the live text.
                        project = projects_store.get_project(page["project_id"])
                        category = categories_store.get_category(page["category_id"])
                        pending = pages_store.pending_version(project, category, page) if project and category else None
                        text = pending or page
                        pages_store.update_page(
                            page["id"], text["title"], page["slug"], text["markdown_content"], target["id"], author
                        )
                except pages_store.ReviewRequiredError:
                    skipped.append({"id": page["id"], "reason": "review_required"})
                    continue
                except content_versions.FrozenVersionError:
                    skipped.append({"id": page["id"], "reason": "frozen"})
                    continue
                done.append(page["id"])
    except git_content_repo.GitContentError as exc:
        raise _git_error_response(exc) from exc
    return {"done": done, "skipped": skipped}


# ---- Search and replace across a project (services/search_replace.py) ----


class ReplaceSearchIn(BaseModel):
    find: str
    replace: str = ""
    case_sensitive: bool = False
    whole_word: bool = False
    # Empty = every language. The version defaults to the one the editor writes to.
    language: str = ""
    version: str | None = None


class ReplaceApplyIn(ReplaceSearchIn):
    # Page id -> the revision the preview showed for it.
    pages: dict[int, str] = Field(min_length=1, max_length=_BULK_MAX)


def _replace_context(project_id: int, body: ReplaceSearchIn):
    project = projects_store.get_project(project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    version = _admin_version(project["slug"], body.version)
    try:
        pattern = search_replace.compile_pattern(body.find, body.case_sensitive, body.whole_word)
    except search_replace.SearchError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return project, version, pattern


@router.post(
    "/projects/{project_id}/replace/preview",
    summary="Find text in every page of a project, before replacing it",
    description="Plain text, not a regular expression; only page bodies are searched. Lists each page with a "
    "match, how many, a few lines around them, and the page's `revision` -- pass that back to apply, so a page "
    "saved in between is skipped instead of overwritten.",
)
def admin_replace_preview(project_id: int, body: ReplaceSearchIn):
    project, version, pattern = _replace_context(project_id, body)
    return search_replace.preview(project, version, pattern, body.language or None)


@router.post(
    "/projects/{project_id}/replace",
    summary="Replace text in the pages of a project, as one commit",
    description="`pages` maps each page id to the revision its preview showed. Pages whose text changed since "
    "are skipped as `changed`. In a project that requires approval, a live page gets a proposal instead of a "
    "new live text.",
)
def admin_replace_apply(project_id: int, body: ReplaceApplyIn, request: Request):
    _require_content_repo()
    project, version, pattern = _replace_context(project_id, body)
    try:
        return search_replace.apply(project, version, pattern, body.find, body.replace, body.pages, _author(request))
    except search_replace.SearchError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except git_content_repo.GitContentError as exc:
        raise _git_error_response(exc) from exc


# ---- Scheduled publishing (services/scheduled_publish.py) ----


class ScheduleIn(BaseModel):
    # ISO 8601 WITH an offset, e.g. 2026-12-01T09:00:00+01:00.
    publish_at: str


def _page_and_project(page_id: int) -> tuple[dict, dict]:
    page = pages_store.get_page(page_id)
    if page is None:
        raise HTTPException(status_code=404, detail="Page not found.")
    project = projects_store.get_project(page["project_id"])
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    return page, project


def _schedule_key(page: dict, project: dict) -> tuple[str, str, str, str]:
    return project["slug"], page["slug"], page["language"], page["version"]


@router.get("/pages/{page_id}/schedule", summary="When this draft goes live by itself, if at all")
def admin_get_schedule(page_id: int):
    page, project = _page_and_project(page_id)
    return {"schedule": scheduled_publish.get(*_schedule_key(page, project))}


@router.put(
    "/pages/{page_id}/schedule",
    summary="Publish this draft at a set time",
    description="`publish_at` is a moment with its UTC offset, in the future. Only for a draft, and not in a "
    "project that requires approval -- there, going live is what the approval does. The page is published by "
    "the scheduler within a minute of the time, in the name of whoever scheduled it.",
)
def admin_set_schedule(page_id: int, body: ScheduleIn, request: Request):
    page, project = _page_and_project(page_id)
    content_versions.ensure_editable(project["slug"], page["version"])
    if page["published"]:
        raise HTTPException(status_code=409, detail="already_published")
    if pages_store.review_required(project):
        raise HTTPException(status_code=409, detail="review_required")
    moment = scheduled_publish.parse(body.publish_at)
    if moment is None:
        raise HTTPException(status_code=400, detail="publish_at must be an ISO 8601 time with an offset.")
    if moment <= datetime.now(timezone.utc):
        raise HTTPException(status_code=400, detail="That time has already passed.")
    return {"schedule": scheduled_publish.set_schedule(*_schedule_key(page, project), moment, _author(request))}


@router.delete("/pages/{page_id}/schedule", summary="Stop this draft from going live by itself")
def admin_cancel_schedule(page_id: int):
    page, project = _page_and_project(page_id)
    return {"cancelled": scheduled_publish.cancel(*_schedule_key(page, project))}


@router.get("/schedule", summary="Every draft that is scheduled to go live, soonest first")
def admin_upcoming_schedule():
    return {"scheduled": scheduled_publish.upcoming()}


@router.put(
    "/pages/{page_id}/meta",
    summary="A page's optional properties: tags, status, owner, expiry, description, preview image, further addresses",
    description="Sets the ones that are sent; blank ones are taken out of the file. Per language. `status`: `new`, "
    "`beta` or `deprecated`. `expires`: a day like 2027-01-31, with `on_expiry` `unpublish` to take the page off the "
    "site after it. 409 `review_required` when words readers see on a live page would change in a project that needs "
    "approval.",
)
def admin_set_page_meta(page_id: int, body: PageMetaIn, request: Request):
    _require_content_repo()
    try:
        page = pages_store.set_meta(page_id, body.model_dump(exclude_unset=True), _author(request))
    except pages_store.ReviewRequiredError as exc:
        raise HTTPException(status_code=409, detail="review_required") from exc
    except git_content_repo.GitContentError as exc:
        raise _git_error_response(exc) from exc
    if page is None:
        raise HTTPException(status_code=404, detail="Page not found.")
    return {"meta": page["meta"]}


class ReviewIn(BaseModel):
    # Empty = take the note off. The date is never a parameter: it is the
    # instance's own, see pages_store.set_review.
    reviewed_by: str = ""


@router.post(
    "/pages/{page_id}/review",
    summary="Mark this page as reviewed, or take the note off again",
    description="Writes `reviewed_by` and today's date into the page's frontmatter, per language -- a "
    "translation is a different text and is reviewed separately. Send an empty `reviewed_by` to remove the "
    "note. This is a NOTE, not a signature: it establishes nothing about identity and carries no legal or "
    "regulatory weight. It is dropped automatically the next time the page's body is edited, so a note that "
    "is present always refers to the words currently on the page.",
)
def admin_review_page(page_id: int, body: ReviewIn, request: Request):
    _require_content_repo()
    if pages_store.get_page(page_id) is None:
        raise HTTPException(status_code=404, detail="Page not found.")
    try:
        page = pages_store.set_review(page_id, body.reviewed_by, _author(request))
    except git_content_repo.GitContentError as exc:
        raise _git_error_response(exc) from exc
    if page is None:
        raise HTTPException(status_code=500, detail="The note was saved but could not be read back -- check the server log.")
    return {"reviewed_by": page["reviewed_by"], "reviewed_at": page["reviewed_at"]}


# ---- Approval before publishing (services/page_review.py) ----


class ReviewSubmitIn(BaseModel):
    # What the reviewer should look at -- optional.
    note: str = ""


class ReviewDecisionIn(BaseModel):
    # What should change -- optional, but a request for changes without one
    # leaves the author guessing.
    comment: str = ""


class ReviewCommentIn(BaseModel):
    # The passage it is about, as the reviewer selected it, and the note.
    quote: str
    text: str


_REVIEW_ERROR_STATUS = {"not_found": 404, "no_comment": 404, "empty": 400, "not_yours": 403}


def _review_action(action, *args):
    _require_content_repo()
    try:
        return action(*args)
    except page_review.ReviewError as exc:
        raise HTTPException(status_code=_REVIEW_ERROR_STATUS.get(exc.code, 409), detail=exc.code) from exc
    except git_content_repo.GitContentError as exc:
        raise _git_error_response(exc) from exc


@router.get(
    "/activity",
    summary="Recent changes to the documentation, attributed",
    description="The content repo's newest commits (default 50, at most 200), each with its author, message, "
    "date and the pages it touched -- including drafts, proposals, reviews and changes made directly in Git. "
    "A page's `title` is \"\" when it no longer exists under that slug.",
)
def admin_activity(limit: int = activity.DEFAULT_LIMIT):
    return {"entries": activity.recent(limit)}


@router.get(
    "/find",
    summary="Pages by title, drafts included",
    description="For jumping to a page: every page of each project's working version whose title or slug holds all "
    "words of `q`, best match first (at most 50).",
)
def admin_find_pages(q: str = "", limit: int = page_finder.DEFAULT_LIMIT):
    return {"pages": page_finder.find(q, limit)}


@router.get(
    "/reviews",
    summary="Everything waiting for approval, oldest first",
    description="One entry per page and language whose text was submitted and not yet decided. `pending` says "
    "whether it is a change to a live page (the live text stays until approval) or a draft that goes live with it.",
)
def admin_review_queue():
    reviews = page_review.queue()
    return {"reviews": reviews, "count": len(reviews)}


@router.get(
    "/review-due",
    summary="Published pages due for a review",
    description="For projects with `review_every: <days>` in their _project.yml: every published page of the "
    "working version whose review note is older than that, or that has none. Never-reviewed pages first "
    "(`days_overdue` null), then the most overdue.",
)
def admin_review_due():
    pages = review_due.due_pages()
    return {"pages": pages, "count": len(pages)}


@router.get(
    "/pages/{page_id}/review/diff",
    summary="What an approval would change",
    description="The live text against the proposed one as a unified diff. For a draft, `live` is null and the "
    "whole draft is new.",
)
def admin_review_diff(page_id: int):
    try:
        return page_review.diff(page_id)
    except page_review.ReviewError as exc:
        raise HTTPException(status_code=404, detail=exc.code) from exc


@router.post("/pages/{page_id}/review/submit", summary="Submit this page (or its proposed changes) for approval")
def admin_review_submit(page_id: int, body: ReviewSubmitIn, request: Request):
    return _review_action(page_review.submit, page_id, _author(request), body.note)


@router.post(
    "/pages/{page_id}/review/approve",
    summary="Approve and publish what was submitted",
    description="Refused with 409 `own_change` for whoever last changed the text (four eyes). Open to read-only "
    "accounts: reviewing is reading.",
)
def admin_review_approve(page_id: int, request: Request):
    return _review_action(page_review.approve, page_id, _author(request))


@router.post("/pages/{page_id}/review/request-changes", summary="Send the submission back with a comment")
def admin_review_request_changes(page_id: int, body: ReviewDecisionIn, request: Request):
    return _review_action(page_review.request_changes, page_id, _author(request), body.comment)


@router.post("/pages/{page_id}/review/withdraw", summary="Take a submission back; the text stays")
def admin_review_withdraw(page_id: int, request: Request):
    return _review_action(page_review.withdraw, page_id, _author(request))


@router.post(
    "/pages/{page_id}/review/comments",
    summary="Comment on a passage of the text under review",
    description="`quote` is the passage (at most 500 characters), `text` the note. Only while there is a proposal "
    "or a draft (409 `no_draft` otherwise). Open to read-only accounts, like approving. The answer is the page's "
    "editor view; `review.comments` lists every comment, `outdated` when its passage is no longer in the text.",
)
def admin_review_add_comment(page_id: int, body: ReviewCommentIn, request: Request):
    view = _review_action(page_review.add_comment, page_id, _author(request), body.quote, body.text)
    page = pages_store.get_page(page_id)
    team_mail.mentioned(body.text, page, projects_store.get_project(page["project_id"]), _author(request))
    return view


@router.post("/pages/{page_id}/review/comments/{comment_id}/resolve", summary="Mark a comment done")
def admin_review_resolve_comment(page_id: int, comment_id: str, request: Request):
    return _review_action(page_review.resolve_comment, page_id, _author(request), comment_id, True)


@router.post("/pages/{page_id}/review/comments/{comment_id}/reopen", summary="Open a resolved comment again")
def admin_review_reopen_comment(page_id: int, comment_id: str, request: Request):
    return _review_action(page_review.resolve_comment, page_id, _author(request), comment_id, False)


@router.delete(
    "/pages/{page_id}/review/comments/{comment_id}",
    summary="Delete your own comment",
    description="403 `not_yours` for somebody else's: resolve it instead.",
)
def admin_review_delete_comment(page_id: int, comment_id: str, request: Request):
    return _review_action(page_review.delete_comment, page_id, _author(request), comment_id)


@router.post(
    "/pages/{page_id}/review/discard",
    summary="Throw away the proposed changes to a live page",
    description="The live page is untouched -- it never had them.",
)
def admin_review_discard(page_id: int, request: Request):
    return _review_action(page_review.discard, page_id, _author(request))


class PageOrderIn(BaseModel):
    page_ids: list[int] = Field(min_length=1, max_length=2000)


@router.post("/categories/{category_id}/pages/order", summary="Put a category's pages in this order")
def admin_order_pages(category_id: int, body: PageOrderIn, request: Request):
    _require_content_repo()
    if categories_store.get_category(category_id) is None:
        raise HTTPException(status_code=404, detail="Category not found.")
    try:
        pages_store.set_order(category_id, body.page_ids, _author(request))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Every page must be in this category.") from exc
    except git_content_repo.GitContentError as exc:
        raise _git_error_response(exc) from exc
    return {"ok": True}


@router.post("/pages/{page_id}/move")
def admin_move_page(page_id: int, direction: int, request: Request):
    _require_content_repo()
    if direction not in (-1, 1):
        raise HTTPException(status_code=400, detail="direction must be -1 or 1.")
    page = pages_store.get_page(page_id)
    if page is None:
        raise HTTPException(status_code=404, detail="Page not found.")
    try:
        pages_store.reorder_page(page["category_id"], page_id, direction, _author(request))
    except git_content_repo.GitContentError as exc:
        raise _git_error_response(exc) from exc
    return {"ok": True}


# ---- Preview links ----
#
# A link that shows ONE unpublished page to somebody with no login here,
# until a date. See services/preview_links_store.py for what it is and, at
# more length, what it deliberately is not.


class PreviewLinkIn(BaseModel):
    days: int = preview_links_store.DEFAULT_DAYS


def _preview_target(page_id: int) -> tuple[dict, dict]:
    """(page row, project row) for a page that exists, or 404. A preview
    link names its page by slug, so both are needed to make or list one."""
    page = pages_store.get_page(page_id)
    if page is None:
        raise HTTPException(status_code=404, detail="Page not found.")
    project = projects_store.get_project(page["project_id"])
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    return page, project


@router.get(
    "/pages/{page_id}/preview-links",
    summary="The live preview links for this page, in this language",
    description="Never the tokens themselves -- those exist once, in the answer to the create call. Expired "
    "links are deleted rather than listed. Per LANGUAGE, like everything else about a page: a link is to one "
    "translation, because that is the text somebody was asked to read.",
)
def admin_list_preview_links(page_id: int):
    page, project = _preview_target(page_id)
    return {
        "links": preview_links_store.list_for_page(
            project["slug"], page["slug"], page["language"], page["version"]
        ),
        "max_links": preview_links_store.MAX_LINKS_PER_PAGE,
        "max_days": preview_links_store.MAX_DAYS,
        "default_days": preview_links_store.DEFAULT_DAYS,
    }


@router.post(
    "/pages/{page_id}/preview-links",
    summary="Make a preview link for this page",
    description="Answers with the token ONCE -- it is stored only as a hash, so it cannot be shown again; a "
    "lost link is replaced by making another. `days` is clamped to 1-90: there is deliberately no link that "
    "never expires, because a draft's audience is a conversation and not the public. 409 when the page "
    "already has the maximum number of live links, which means one should be revoked rather than the limit "
    "raised.",
)
def admin_create_preview_link(page_id: int, body: PreviewLinkIn, request: Request):
    page, project = _preview_target(page_id)
    link = preview_links_store.create(
        project["slug"], page["slug"], page["language"], page["version"],
        body.days, _author(request),
    )
    if link is None:
        raise HTTPException(
            status_code=409,
            detail=f"This page already has {preview_links_store.MAX_LINKS_PER_PAGE} preview links. "
            "Revoke one before making another.",
        )
    return link


@router.delete("/preview-links/{link_id}", summary="Revoke one preview link")
def admin_revoke_preview_link(link_id: int):
    if not preview_links_store.revoke(link_id):
        raise HTTPException(status_code=404, detail="Preview link not found.")
    return {"ok": True}


@router.delete("/pages/{page_id}")
def admin_delete_page(page_id: int, request: Request):
    _require_content_repo()
    if pages_store.get_page(page_id) is None:
        raise HTTPException(status_code=404, detail="Page not found.")
    try:
        pages_store.delete_page(page_id, _author(request))
    except git_content_repo.GitContentError as exc:
        raise _git_error_response(exc) from exc
    return {"ok": True}


# ---- Page history ----
#
# Every page is a file in a git repository and every save is a commit, so the
# full history -- who changed what, when, and why -- already exists; these
# three routes are what make it reachable from inside the app.
#
# ADMIN-ONLY, and that is a decision rather than an accident of where the file
# sits: the content repo is private, and commit messages and author names are
# its internal record. The public site shows a date and nothing else (see
# routers/public_content.py's `last_updated`), so nothing here leaks through
# it.
#
# Two reads and one write. The write is an ordinary write -- same frozen-version
# refusal, same commit-and-push path, same reindex as saving a page in the
# editor -- and it only ever ADDS a commit.


@router.get(
    "/pages/{page_id}/history",
    summary="A page's commits in the content repo, newest first",
    description="The history of THIS page in THIS language: a page's translations are separate files with "
    "separate histories, and `path` names the file so the panel showing them can say which. Follows renames "
    "-- a page rename moves its file, and the history spans the move (the commit that did it carries "
    "`renamed_from`). An empty `commits` list is a normal answer for an instance with no content repo, a "
    "repo with no commits, or a page whose file has never been committed.",
)
def admin_page_history(page_id: int, limit: int = 25):
    history = pages_store.page_history(page_id, limit)
    if history is None:
        raise HTTPException(status_code=404, detail="Page not found.")
    return history


@router.get(
    "/pages/{page_id}/history/{sha}",
    summary="One version of a page, with the diff that produced it",
    description="The title and Markdown this page held at that commit, plus a unified diff of what the commit "
    "changed in this file. `sha` has to be one from this page's own history -- anything else is a 404, which "
    "is also what keeps a hand-crafted sha from reading some other file in the repo. On the commit that "
    "CREATED the file (`status` is \"A\") there is no predecessor to compare against and the diff is the whole "
    "file as additions.",
)
def admin_page_version(page_id: int, sha: str):
    version = pages_store.page_at_commit(page_id, sha)
    if version is None:
        raise HTTPException(status_code=404, detail="No such version of this page.")
    return version


@router.post(
    "/pages/{page_id}/restore/{sha}",
    summary="Restore an older version of a page",
    description="Writes the title and Markdown of that commit back as a NEW commit on top of the history. "
    "Nothing is rewritten, reverted or deleted -- the version being replaced stays in the log, and undoing a "
    "restore is the same call again on the commit above it. The page's position, its published state and its "
    "address (slug) are left exactly as they are; see services/pages_store.restore_page for why each. A frozen "
    "documentation version refuses this like any other write, with the frozen message.",
)
def admin_restore_page(page_id: int, sha: str, request: Request):
    _require_content_repo()
    page = pages_store.get_page(page_id)
    if page is None:
        raise HTTPException(status_code=404, detail="Page not found.")
    try:
        restored = pages_store.restore_page(page_id, sha, _author(request))
    except git_content_repo.GitContentError as exc:
        raise _git_error_response(exc) from exc
    if restored is None:
        raise HTTPException(status_code=404, detail="No such version of this page.")
    # `id` and `slug` like every other page write answers with, so the editor
    # can reload the page it just changed without assuming anything survived.
    return {"ok": True, "id": restored["id"], "slug": restored["slug"], "sha": sha}


# ---- Documentation versions ----
#
# Keyed by project SLUG, like the asset routes: a version is a directory in
# the content repo, and its own id is that directory's name -- there is no
# database row for a version, only for the categories and pages inside it.
#
# Freezing is the only write that CREATES a version, and it is deliberately
# the only one that can restructure a project: on a project's first freeze it
# also moves the existing content down into `current/`. Both happen in one
# commit (see content_versions.freeze), so the repo's history never has a
# state where the content is in neither shape.


class VersionIn(BaseModel):
    # The directory name and URL segment, e.g. "v2.0". Normalized (not
    # slugified -- that would eat the dot) and validated server-side; the
    # form shows what it will become before anything happens.
    id: str
    # What the switcher calls it, e.g. "2.0".
    label: str


def _versions_response(project_slug: str) -> dict:
    document = content_versions.read_versions(project_slug)
    return {
        "versioned": document is not None,
        "current_id": content_versions.CURRENT_ID,
        "current_label": document["current_label"] if document else content_versions.DEFAULT_CURRENT_LABEL,
        "default": document["default"] if document else "",
        "writable": content_versions.writable_version(project_slug),
        "versions": document["versions"] if document else [],
        # What a FIRST freeze would move into current/ -- shown in the
        # confirmation, because that freeze is the one that restructures the
        # project's directory and the user should see it named beforehand.
        "would_move": content_versions.would_move(project_slug),
    }


@router.get(
    "/projects/{project_slug}/versions",
    summary="A project's documentation versions",
    description="`versioned` is false for a project that has never frozen one -- its content sits directly in "
    "the project directory and it has no version in its URLs at all. `would_move` is what a first freeze would "
    "move into current/, for the confirmation to name before anything happens.",
)
def admin_list_versions(project_slug: str):
    _project_by_slug(project_slug)
    return _versions_response(project_slug)


@router.post(
    "/projects/{project_slug}/versions",
    summary="Freeze the current docs as a new version",
    description="Copies the working version to content/<project>/<id>/ byte for byte and records it in "
    "_versions.yml. On the project's FIRST freeze it first moves the project's categories and assets/ into "
    "current/ -- all in one commit, and without rewriting a single page's Markdown (a page stays exactly one "
    "directory above assets/, so its ../assets/ links still resolve). The new version is read-only from then on.",
)
def admin_freeze_version(project_slug: str, body: VersionIn, request: Request):
    _require_content_repo()
    project = _project_by_slug(project_slug)
    version_id = content_versions.normalize_id(body.id)
    label = body.label.strip()
    reason = content_versions.rejection_reason(project_slug, version_id, label, body.id)
    if reason is not None:
        raise HTTPException(status_code=400, detail=reason)

    first_freeze = not content_versions.is_versioned(project_slug)
    paths = content_versions.freeze(project_slug, version_id, label)
    message = f"Freeze version {label} ({version_id}) of {project['name']}"
    if first_freeze:
        # Spelled out in the commit, because this is the commit that moved
        # every file in the project and someone reading `git log` later
        # deserves to know why without opening the diff.
        message += (
            f"\n\nFirst frozen version of this project: its categories and assets/ moved into current/, "
            f"and current/ was copied to {version_id}/. Page sources are unchanged -- a page still sits one "
            f"directory above assets/, so its ../assets/ links still resolve."
        )
    try:
        git_content_repo.commit_and_push(paths, message, _author(request))
    except git_content_repo.GitContentError as exc:
        raise _git_error_response(exc) from exc
    content_sync.full_sync()
    return {"id": version_id, "label": label, "first_freeze": first_freeze, **_versions_response(project_slug)}


@router.delete(
    "/projects/{project_slug}/versions/{version_id}",
    summary="Delete a frozen version",
    description="Removes content/<project>/<version>/ and its _versions.yml entry in one commit. The working "
    "version can never be deleted this way -- it is the project's content, not a snapshot of it.",
)
def admin_delete_version(project_slug: str, version_id: str, request: Request):
    _require_content_repo()
    project = _project_by_slug(project_slug)
    if version_id == content_versions.CURRENT_ID:
        raise HTTPException(
            status_code=400,
            detail="The current version can't be deleted -- it is the project's content, not a frozen snapshot.",
        )
    document = content_versions.read_versions(project_slug)
    entry = next((v for v in document["versions"] if v["id"] == version_id), None) if document else None
    if entry is None:
        raise HTTPException(status_code=404, detail="Version not found.")

    paths = content_versions.delete_version(project_slug, version_id)
    try:
        git_content_repo.commit_and_push(
            paths, f"Remove version {entry['label']} ({version_id}) of {project['name']}", _author(request)
        )
    except git_content_repo.GitContentError as exc:
        raise _git_error_response(exc) from exc
    content_sync.full_sync()
    return _versions_response(project_slug)


# ---- Image assets ----
#
# Keyed by project SLUG, not by the numeric id every route above uses: an
# asset has no database row of its own (it's a plain file, not something the
# search index has any use for), so the slug -- which IS its directory name
# on disk and the path segment in its public URL -- is the only identifier
# these three endpoints need to look anything up.


def _asset_project(project_slug: str) -> dict:
    return _project_by_slug(project_slug)


def _asset_info(project_slug: str, filename: str, size: int, version: str) -> dict:
    # markdown_path() carries no version: a page sits exactly one directory
    # above its own version's assets/ folder, so `../assets/x.png` is right
    # in both shapes -- which is precisely why freezing a version never has
    # to rewrite a page. It is also exactly what a `_category.yml`'s cover
    # `image:` needs, for the same reason: that file sits one directory
    # above assets/ too.
    #
    # The other two DO need the version spelled out, and take it from the
    # caller rather than assuming the writable one: `project_path` is what a
    # `_project.yml`'s cover `image:` needs (that file stays at the project
    # level when a project is versioned, so assets/ is one directory further
    # down from there), and `url` is addressed from outside the repo's
    # directory structure altogether.
    return {
        "filename": filename,
        "size": size,
        "markdown_path": content_assets.markdown_path(filename),
        "project_path": content_assets.project_relative_path(filename, version),
        "url": content_assets.public_url(project_slug, filename, version),
    }


# ---- Import (services/importer.py) ----


async def _read_import_body(request: Request) -> bytes:
    chunks: list[bytes] = []
    total = 0
    async for chunk in request.stream():
        total += len(chunk)
        if total > importer.MAX_UPLOAD_BYTES:
            raise HTTPException(
                status_code=413,
                detail=f"The archive is larger than {importer.MAX_UPLOAD_BYTES // (1024 * 1024)} MB.",
            )
        chunks.append(chunk)
    return b"".join(chunks)


def _import_target(project: str, name: str) -> dict:
    if bool(project.strip()) == bool(name.strip()):
        raise HTTPException(status_code=400, detail="Name either an existing project or a new project, not both.")
    return {"project_slug": project.strip(), "new_project_name": name.strip()}


@router.post(
    "/import/preview",
    summary="What importing this ZIP would do -- writes nothing",
    description="The body is the ZIP itself (at most 50 MB). `project` = an existing project's slug, or `name` = "
    "the name of a new one. Answers with the categories and pages it would create, the images it would copy, "
    "and everything it could not take over.",
)
async def admin_import_preview(request: Request, project: str = "", name: str = ""):
    target = _import_target(project, name)
    data = await _read_import_body(request)
    try:
        result = await run_in_threadpool(importer.plan, data, **target)
    except importer.ImportError_ as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return result.summary()


@router.post(
    "/import",
    summary="Import a ZIP of Markdown files -- every page as a draft, one commit",
    description="Same body and parameters as the preview. Nothing is overwritten: names that are taken get `-2`. "
    "Reverting the commit undoes the import.",
)
async def admin_import(request: Request, project: str = "", name: str = "", filename: str = ""):
    _require_content_repo()
    target = _import_target(project, name)
    data = await _read_import_body(request)
    try:
        return await run_in_threadpool(
            importer.apply, data, _author(request), archive_name=filename.strip()[:120], **target
        )
    except importer.ImportError_ as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except git_content_repo.GitContentError as exc:
        raise _git_error_response(exc) from exc


class GitImportIn(BaseModel):
    url: str
    branch: str = ""
    # A folder inside the repository, e.g. "docs". Blank = all of it.
    path: str = ""
    # For a private repository: used for this clone only, never stored.
    token: str = ""


def _git_archive(body: GitImportIn) -> bytes:
    return import_git.archive(body.url, branch=body.branch, subdir=body.path, token=body.token)


@router.post(
    "/import/git/preview",
    summary="What importing from a Git repository would do -- writes nothing",
    description="Clones `url` (https only, one commit deep) and answers like the ZIP preview. `path` limits it "
    "to one folder, `branch` picks another branch, `token` opens a private repository and is not stored. "
    "`project` / `name` as for the ZIP import.",
)
async def admin_import_git_preview(body: GitImportIn, project: str = "", name: str = ""):
    target = _import_target(project, name)
    try:
        data = await run_in_threadpool(_git_archive, body)
        result = await run_in_threadpool(importer.plan, data, **target)
    except importer.ImportError_ as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return result.summary()


@router.post(
    "/import/git",
    summary="Import from a Git repository -- every page as a draft, one commit",
    description="Same body and parameters as the preview. The repository is cloned again, so what is imported "
    "is its state now.",
)
async def admin_import_git(body: GitImportIn, request: Request, project: str = "", name: str = ""):
    _require_content_repo()
    target = _import_target(project, name)
    label = body.url.strip().rstrip("/").rsplit("/", 1)[-1][:120]
    try:
        data = await run_in_threadpool(_git_archive, body)
        return await run_in_threadpool(importer.apply, data, _author(request), archive_name=label, **target)
    except importer.ImportError_ as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except git_content_repo.GitContentError as exc:
        raise _git_error_response(exc) from exc


async def _read_capped_body(request: Request) -> bytes | None:
    """None = the upload went past the size limit. Read chunk by chunk and
    bail at the limit rather than `await request.body()`, which would buffer
    a deliberately huge upload in full before anything got the chance to
    reject it."""
    chunks: list[bytes] = []
    total = 0
    async for chunk in request.stream():
        total += len(chunk)
        if total > content_assets.MAX_ASSET_BYTES:
            return None
        chunks.append(chunk)
    return b"".join(chunks)


async def _read_validated_image(request: Request, filename: str) -> bytes:
    """Body bytes of an image upload, size-capped and content-checked, or the
    right HTTPException. Shared by the project uploader and the branding
    uploader further down so a logo goes through the identical extension +
    magic-number + SVG-script screening a page's screenshot does."""
    data = await _read_capped_body(request)
    if data is None:
        raise HTTPException(
            status_code=413,
            detail=f"That image is larger than the {content_assets.MAX_ASSET_BYTES // (1024 * 1024)} MB limit.",
        )
    reason = content_assets.rejection_reason(filename, data)
    if reason is not None:
        raise HTTPException(status_code=400, detail=reason)
    return data


@router.get(
    "/projects/{project_slug}/assets",
    summary="List a project's images",
    description="Everything under content/<project-slug>/assets/, with the relative path to paste into a page.",
)
def admin_list_assets(project_slug: str, version: str | None = None):
    # A read, so it follows the version being LOOKED at, like every other
    # admin read -- listing the writable version's images while the editor
    # shows a frozen one would offer images that page cannot reference.
    _asset_project(project_slug)
    resolved = _admin_version(project_slug, version)
    return {
        "assets": [
            _asset_info(project_slug, a["filename"], a["size"], resolved)
            for a in content_assets.list_assets(project_slug, resolved)
        ]
    }


@router.post(
    "/projects/{project_slug}/assets",
    summary="Upload an image into a project",
    description="The request BODY is the raw image bytes (not a multipart form -- parsing multipart would mean "
    "adding python-multipart to requirements.txt, and a single-file upload doesn't need it); `filename` is a "
    "query parameter. The stem is slugified and the real extension kept; an existing name gets -2, -3, ... "
    "rather than being overwritten. Max 10 MB, and the bytes themselves are checked against the extension.",
)
async def admin_upload_asset(project_slug: str, filename: str, request: Request, version: str | None = None):
    _require_content_repo()
    project = _asset_project(project_slug)

    # Resolved and checked like every other admin write, rather than always
    # forced to the writable version: an upload aimed at a frozen version
    # used to answer 200 and quietly put the file in `current`, so the
    # caller was told a file exists somewhere it doesn't. Frozen means
    # frozen here too -- ensure_writable raises FrozenVersionError, which
    # main.py turns into the same 403 every other frozen write gets.
    resolved = _admin_version(project_slug, version)
    content_versions.ensure_writable(project_slug, resolved)

    data = await _read_validated_image(request, filename)
    # Reading the body is the only part that needs the event loop. Writing,
    # committing and pushing are blocking (a push is network I/O), and done
    # here directly they stalled every other request of the process.
    return await run_in_threadpool(_store_project_asset, project_slug, project, filename, data, resolved, _author(request))


def _store_project_asset(project_slug: str, project: dict, filename: str, data: bytes, resolved: str, author: str) -> dict:
    data = image_metadata.strip(data)
    stored_name = content_assets.unique_filename(project_slug, filename, resolved)
    path = content_assets.write_asset(project_slug, stored_name, data, resolved)
    try:
        git_content_repo.commit_and_push([path], f"Add image: {stored_name} ({project['name']})", author)
    except git_content_repo.GitContentError as exc:
        raise _git_error_response(exc) from exc
    return _asset_info(project_slug, stored_name, len(data), resolved)


@router.delete(
    "/projects/{project_slug}/assets/{filename}",
    summary="Delete a project's image",
    description="Removes the file and commits the deletion. Pages still referencing it are left alone -- the "
    "image just stops rendering, which is visible in the editor preview, rather than the delete silently "
    "rewriting someone's Markdown.",
)
def admin_delete_asset(project_slug: str, filename: str, request: Request, version: str | None = None):
    _require_content_repo()
    project = _asset_project(project_slug)
    if "/" in filename or "\\" in filename or filename in (".", ".."):
        # A bare filename inside the project's own assets/ folder is the only
        # thing this endpoint ever addresses; anything path-shaped is a
        # traversal attempt, not a typo worth guessing at.
        raise HTTPException(status_code=400, detail="A filename can't contain a path separator.")

    resolved = _admin_version(project_slug, version)
    content_versions.ensure_writable(project_slug, resolved)
    paths = content_assets.delete_asset(project_slug, filename, resolved)
    if not paths:
        raise HTTPException(status_code=404, detail="Asset not found.")
    try:
        git_content_repo.commit_and_push(paths, f"Remove image: {filename} ({project['name']})", _author(request))
    except git_content_repo.GitContentError as exc:
        raise _git_error_response(exc) from exc
    return {"ok": True}


# ---- Site branding ----
#
# Instance-level, so nothing here is keyed by a project at all: it edits
# content/_site.yml and content/_site/ at the top of the content repo (see
# services/site_branding.py for why branding lives in the repo rather than in
# a database row). Writes commit and push exactly like every other admin
# write above; there is no content_sync.full_sync() call because branding has
# no database index to rebuild -- the file IS the state, read on each request.


class FooterLinkIn(BaseModel):
    label: str = ""
    url: str = ""
    column: str = ""


class AnnouncementIn(BaseModel):
    text: str = ""
    text_i18n: dict[str, str] = {}
    link: str = ""


class SiteBrandingIn(BaseModel):
    name: str = ""
    tagline: str = ""
    # Same per-language shape the project/category forms post (see
    # _clean_i18n). `languages:` itself is NOT accepted here -- it decides
    # how every page file in the repo is named, so it is edited in the file,
    # and site_branding.write_branding() re-emits it from there.
    name_i18n: dict[str, str] = {}
    tagline_i18n: dict[str, str] = {}
    footer_text_i18n: dict[str, str] = {}
    # Filenames inside _site/, put there by the upload endpoint below -- an
    # unknown or path-shaped name simply resolves to no URL when read back
    # (site_branding._asset_field), it can never point outside the folder.
    logo: str = ""
    logo_dark: str = ""
    favicon: str = ""
    accent: str = ""
    footer_text: str = ""
    footer_links: list[FooterLinkIn] = []
    # The small "Made with DocuWaves" footer line; on unless switched off.
    powered_by: bool = True
    announcement: AnnouncementIn = AnnouncementIn()
    # {"surface", "radius", "header"}; site_branding._appearance validates.
    appearance: dict[str, str] = {}
    custom_css: str = ""
    # {"umami_url": ..., "umami_website_id": ...}, or absent for an instance
    # that measures nothing. A free-form mapping here rather than a model,
    # because site_branding._analytics is the validator either way and a
    # second declaration of the same two fields is a second thing to keep in
    # step -- anything it doesn't recognize is dropped before it reaches the
    # file, not stored and filtered later.
    analytics: dict[str, str] = {}
    # {"template", "header", "footer", "page_numbers", "logo"} -- free-form
    # for the same reason; site_branding._pdf is the validator.
    pdf: dict[str, str | bool] = {}


@router.get(
    "/site",
    summary="This instance's branding, for the admin form",
    description="The same resolved values GET /api/public/site returns, including the raw configured "
    "filenames so the form can show which logo/favicon is currently selected.",
)
def admin_get_site():
    return site_branding.read_branding()


@router.put(
    "/site",
    summary="Save this instance's branding",
    description="Writes content/_site.yml, then commits and pushes it. Values are normalized on the way in "
    "with the same validators reading uses: a colour that isn't #rgb/#rrggbb, a footer link that isn't "
    "http(s)/mailto/site-relative, and an analytics pair that isn't an http(s) `.js` URL plus a plain website "
    "id are dropped rather than stored. Returns the branding as it now reads back.",
)
def admin_update_site(body: SiteBrandingIn, request: Request):
    _require_content_repo()
    before = site_branding.read_branding()
    paths = site_branding.write_branding(body.model_dump())
    try:
        git_content_repo.commit_and_push(paths, "Update site branding", _author(request))
    except git_content_repo.GitContentError as exc:
        raise _git_error_response(exc) from exc
    after = site_branding.read_branding()
    # Which settings changed, by name -- not their values: an analytics id
    # or a footer link is not something a log needs to repeat.
    changed = sorted(key for key in set(before) | set(after) if before.get(key) != after.get(key))
    admin_log.record(request, "branding.update", "", ", ".join(changed) or "no change")
    return after


@router.post(
    "/site/assets",
    summary="Upload a branding image (logo, dark logo or favicon)",
    description="Raw image bytes as the request BODY, `filename` as a query parameter -- same contract, same "
    "size limit and same content validation as a project's image upload. Stored in content/_site/ under a "
    "slugified, never-overwriting name and committed. Saving the branding form afterwards is what points "
    "_site.yml at the new file.",
)
async def admin_upload_site_asset(filename: str, request: Request):
    _require_content_repo()
    data = await _read_validated_image(request, filename)
    stored = await run_in_threadpool(_store_site_asset, filename, data, _author(request))
    await run_in_threadpool(admin_log.record, request, "branding.image", stored["filename"], f"{len(data)} bytes")
    return stored


def _store_site_asset(filename: str, data: bytes, author: str) -> dict:
    stored_name = site_branding.unique_asset_filename(filename)
    path = site_branding.write_site_asset(stored_name, data)
    try:
        git_content_repo.commit_and_push([path], f"Add branding image: {stored_name}", author)
    except git_content_repo.GitContentError as exc:
        raise _git_error_response(exc) from exc
    return {"filename": stored_name, "size": len(data), "url": site_branding.asset_url(stored_name)}


# ---- Reader feedback ----


@router.get(
    "/diagnostics",
    summary="Is this instance all right?",
    description="Everything an operator would otherwise go into the container to find out: which database, "
    "which languages, how many pages and how many of them are drafts, how much disk is left, when the index "
    "was last rebuilt, which files it could not take, and whether the content repo is writable and its remote "
    "reachable. Contains no secrets -- no token values, no password hash, no remote URL (it carries the push "
    "token) and no environment dump -- because this is the page an operator screenshots into a forum thread.",
)
def admin_diagnostics():
    return diagnostics.report()


@router.get(
    "/update-check",
    summary="Is there a newer DocuWaves?",
    description="Compares this instance's release with the latest release on GitHub, asked at most once a day. "
    "`newer` is true when an update exists. Builds without a release number (`latest`, `dev`) and instances "
    "with `UPDATE_CHECK=off` never report one.",
)
def admin_update_check():
    return update_check.status()

# ---- Export ----


@router.get(
    "/export/summary",
    summary="What an export would contain, without building one",
    description="File count and byte size of the content repo, how many reader votes there are, and whether "
    "there is a version history to bundle -- so the download can say how big it is before it is a download.",
)
def admin_export_summary():
    return backup.summary()


@router.get(
    "/export",
    summary="Download this instance's documentation as one zip",
    description="Contains the content repo's working tree (readable Markdown and YAML), its complete version "
    "history as a `git bundle`, the reader feedback that lives in the database rather than in the repo, and a "
    "README explaining how to restore it. Deliberately contains NO credentials -- not the admin password "
    "hash, not sessions, not API tokens, not preview links. The history travels as a bundle rather than as "
    "the `.git` directory precisely because that directory's config holds the remote's push token.",
)
def admin_export(request: Request):
    # A real file, deleted after the response has been sent: the archive is
    # as big as the documentation is, and assembling one in memory per
    # concurrent download is a way to lose the instance to a click.
    handle = tempfile.NamedTemporaryFile(prefix="docuwaves-export-", suffix=".zip", delete=False)
    handle.close()
    path = Path(handle.name)
    try:
        backup.build_archive(path)
    except OSError as exc:
        path.unlink(missing_ok=True)
        raise HTTPException(status_code=500, detail=f"The export could not be written: {exc}") from exc
    admin_log.record(request, "export.download", backup.archive_name())
    return FileResponse(
        path,
        media_type="application/zip",
        filename=backup.archive_name(),
        background=BackgroundTask(path.unlink, missing_ok=True),
    )


@router.get(
    "/export/static",
    summary="Download the public documentation as a static website",
    description="A zip of plain HTML files that need no DocuWaves to open: published pages of every project "
    "that is not private, in its default version and the site's default language, with their images "
    "(services/static_export.py). Diagrams and formulas stay as their source text.",
)
def admin_export_static(request: Request):
    handle = tempfile.NamedTemporaryFile(prefix="docuwaves-site-", suffix=".zip", delete=False)
    handle.close()
    path = Path(handle.name)
    try:
        static_export.build(path)
    except OSError as exc:
        path.unlink(missing_ok=True)
        raise HTTPException(status_code=500, detail=f"The export could not be written: {exc}") from exc
    admin_log.record(request, "export.static", static_export.archive_name())
    return FileResponse(
        path,
        media_type="application/zip",
        filename=static_export.archive_name(),
        background=BackgroundTask(path.unlink, missing_ok=True),
    )


@router.get(
    "/log",
    summary="What administrators did to the instance",
    description="Accounts, API tokens, branding and exports: when, who, from which address, what and to what, "
    "newest first (services/admin_log.py). Page changes are not here -- they are commits, see /activity. "
    "Pass `before` (an entry id) for the next page.",
)
def admin_log_entries(limit: int = 100, before: int | None = None):
    return {"entries": admin_log.entries(limit, before)}


@router.get(
    "/log.csv",
    summary="The whole log as a CSV file",
    description="Every entry kept, oldest first, for an audit or a spreadsheet.",
)
def admin_log_csv(request: Request):
    data = admin_log.as_csv()
    admin_log.record(request, "log.download")
    return Response(
        data, media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="docuwaves-log.csv"', "Cache-Control": "no-store"},
    )


@router.get(
    "/page-views",
    summary="The most opened pages, and how often per day",
    description="Counted without address, account or cookie (services/page_views.py). `enabled` false unless "
    "PAGE_VIEWS=on.",
)
def admin_page_views(days: int = Query(default=30, ge=7, le=180)):
    if not page_views.is_enabled():
        return {"enabled": False, "pages": [], "days": []}
    return {"enabled": True, "pages": page_views.top(days), "days": page_views.by_day(days)}


@router.get("/feedback", summary="Pages readers voted on, worst ratio first")
def admin_feedback(project: str = ""):
    return {"pages": page_feedback_store.summary(project)}


@router.get("/feedback/comments", summary="Readers' notes after their vote, newest first")
def admin_feedback_comments(project: str = "", page: str = ""):
    return {"comments": page_feedback_store.comments(project, page)}


@router.delete("/feedback/{project_slug}/{page_slug}", summary="Forget one page's votes")
def admin_clear_feedback(project_slug: str, page_slug: str):
    """Used after a page has been rewritten: the old votes are about text
    nobody can read any more, and leaving them makes the new page look bad
    for a fault it no longer has."""
    return {"cleared": page_feedback_store.clear(project_slug, page_slug)}


@router.get(
    "/search-gaps",
    summary="What readers searched for and did not find",
    description="A tally of searches that found nothing -- the words, the language and project, how often, first "
    "and last day; never who searched (services/search_gaps.py). `enabled` false when SEARCH_GAPS=off.",
)
def admin_search_gaps(limit: int = 50):
    # can_draft: whether "draft with AI" can be offered (services/gap_drafts.py).
    return {"enabled": search_gaps.is_enabled(), "gaps": search_gaps.top(limit), "can_draft": doc_chat.is_enabled()}


class GapDraftIn(BaseModel):
    query: str
    project_slug: str = ""
    language: str = ""


@router.post(
    "/search-gaps/draft",
    summary="A first draft for a page readers searched for",
    description="Uses the documentation chat's model, and only facts from existing pages: everything the docs "
    "do not say comes back as a **TODO:** line. Nothing is saved; the editor opens it as a new unpublished page. "
    "409 `not_configured` without a chat model, 502 when the model fails.",
)
def admin_draft_from_gap(body: GapDraftIn, request: Request):
    project_access.require_write(request, body.project_slug or None)
    language = body.language or site_languages.default_language()
    try:
        return gap_drafts.draft(body.query, language, body.project_slug)
    except doc_chat.ChatError as exc:
        code = str(exc)
        status = 409 if code == "not_configured" else 400 if code == "empty_question" else 502
        raise HTTPException(status_code=status, detail=code) from exc


class WritingHelpIn(BaseModel):
    text: str = Field(max_length=writing_help.MAX_TEXT * 2)
    action: str
    project_slug: str = ""
    language: str = ""


@router.post(
    "/writing-help",
    summary="Rephrase, shorten, simplify, correct or summarise a selection with AI",
    description="Uses the documentation chat's model on the selected text only, with no facts added "
    "(services/writing_help.py). `action` is rephrase, shorten, simplify, fix or summarize. Nothing is saved: "
    "the editor shows the suggestion and the author decides. 409 `not_configured` without a chat model, "
    "400 for an empty or too long text or an unknown action, 502 when the model fails.",
)
def admin_writing_help(body: WritingHelpIn, request: Request):
    project_access.require_write(request, body.project_slug or None)
    language = body.language or site_languages.default_language()
    try:
        return {"text": writing_help.rewrite(body.text, body.action, language)}
    except doc_chat.ChatError as exc:
        code = str(exc)
        status = 409 if code == "not_configured" else 400 if code in ("empty_question", "unknown_action", "too_long") else 502
        raise HTTPException(status_code=status, detail=code) from exc


class TranslationDraftIn(BaseModel):
    title: str = Field(default="", max_length=500)
    markdown: str = Field(default="", max_length=translation_drafts.MAX_TEXT * 2)
    source_language: str
    target_language: str
    project_slug: str = ""


@router.post(
    "/translation-draft",
    summary="A first draft of a translation, with AI",
    description="Translates a page's title and text into another language with the documentation chat's model "
    "(services/translation_drafts.py); code is taken out first and put back unchanged. Nothing is saved: the "
    "editor shows the draft in the empty translation, and the author checks and saves it. 409 `not_configured` "
    "without a chat model, 400 for empty or too long text or the same language twice, 502 when the model fails.",
)
def admin_translation_draft(body: TranslationDraftIn, request: Request):
    project_access.require_write(request, body.project_slug or None)
    try:
        return translation_drafts.draft(body.title, body.markdown, body.source_language, body.target_language)
    except doc_chat.ChatError as exc:
        code = str(exc)
        status = 409 if code == "not_configured" else 400 if code in ("empty_question", "too_long", "same_language") else 502
        raise HTTPException(status_code=status, detail=code) from exc


@router.delete("/search-gaps/{gap_id}", summary="Forget one search, e.g. once a page covers it")
def admin_forget_search_gap(gap_id: int):
    return {"cleared": search_gaps.forget(gap_id)}


@router.delete("/search-gaps", summary="Clear the whole list")
def admin_clear_search_gaps():
    return {"cleared": search_gaps.forget()}


class FixLinkIn(BaseModel):
    target: str = Field(min_length=1, max_length=2000)
    replacement: str = Field(min_length=1, max_length=2000, pattern=r"^[^\s()<>]+$")


@router.post(
    "/pages/{page_id}/fix-link",
    summary="Replace the target of one link in a page",
    description="Every link of the page to `target` leads to `replacement` afterwards; the rest of the text stays. "
    "409 `not_in_page` when the page's own text has no such link, e.g. because a snippet brings it in.",
)
def admin_fix_link(page_id: int, body: FixLinkIn, request: Request):
    _require_content_repo()
    page = pages_store.get_page(page_id)
    if page is None:
        raise HTTPException(status_code=404, detail="Page not found.")
    # The text an editor would open: a waiting proposal's, when there is one.
    view = page_review.editor_view(page)
    text = page_links.replace_target(view, body.target, body.replacement)
    if text is None:
        raise HTTPException(status_code=409, detail="not_in_page")
    try:
        pages_store.update_page(
            page_id, view["title"], page["slug"], text, page["category_id"], _author(request),
            expected_revision=pages_store.page_revision(view),
        )
    except pages_store.PageChangedError as exc:
        raise HTTPException(status_code=409, detail="page_changed") from exc
    except git_content_repo.GitContentError as exc:
        raise _git_error_response(exc) from exc
    return {"ok": True}


@router.get(
    "/page-links",
    summary="Which pages link to these",
    description="`ids`: page ids, separated by commas. The pages of any project that link to one of them, without "
    "the pages themselves: what deleting them would leave with a dead link.",
)
def admin_page_links(ids: str):
    wanted = [int(i) for i in ids.split(",") if i.strip().isdecimal()][:_BULK_MAX]
    return {"pages": page_links.linking_to(wanted)}


@router.get(
    "/quality",
    summary="What could be better about the content",
    description="With `project`: its findings by check, the score from 0 to 100, how the score went, and the "
    "external links. Without: the score of every project (services/quality.py).",
)
def admin_quality(project: str = ""):
    if not project:
        reports = [(p, quality.report(p)) for p in projects_store.list_projects()]
        return {
            "projects": [
                {"slug": p["slug"], "name": p["name"], **{k: r[k] for k in ("pages", "score", "errors", "warnings")}}
                for p, r in reports
            ]
        }
    row = projects_store.get_project_by_slug(project)
    if row is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    result = quality.report(row)
    quality.record(result)
    return {**result, "history": quality.history(project)}


class WritingRulesIn(BaseModel):
    rules: dict[str, str] = Field(max_length=writing_rules.MAX_RULES)


@router.get("/writing-rules", summary="Words this site avoids, and what to write instead")
def admin_read_writing_rules():
    return {"rules": writing_rules.read()}


@router.put(
    "/writing-rules",
    summary="Replace the writing rules",
    description="`rules`: word or phrase -> what to write instead, blank for \"leave it out\". 400 names the first "
    "rule that is wrong.",
)
def admin_write_writing_rules(body: WritingRulesIn, request: Request):
    _require_content_repo()
    try:
        path = writing_rules.write(body.rules)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    try:
        git_content_repo.commit_and_push([path], "Update writing rules", _author(request))
    except git_content_repo.GitContentError as exc:
        raise _git_error_response(exc) from exc
    return {"rules": writing_rules.read()}


@router.get("/link-check", summary="Links in published pages that no longer resolve")
def admin_link_check(project: str = ""):
    """External URLs are deliberately not fetched -- see link_check's module
    docstring for why."""
    return {"broken": link_check.broken_links(project)}
