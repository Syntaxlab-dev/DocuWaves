"""Read-only content endpoints for the public-facing site -- no
authentication (see auth_guard.py's unconditional /api/public/* exemption),
and every query here filters to published=True: an unpublished page must
never be reachable through this router by slug-guessing, only through the
admin endpoints.

Every content route takes an optional `lang`: the content language being
read, which the frontend takes from the URL's own `/de/...` prefix. It is
normalized here rather than trusted (_language()), so a hand-typed
`?lang=zz` reads the default language instead of returning nothing, and an
instance with no `languages:` configured ignores the parameter entirely and
answers exactly as it did before this existed.

A project's routes also take an optional `version`, from the URL's
`/p/<project>/v2.0/...` segment. Unlike `lang`, an unknown one is a 404
rather than a silent fall back to the default: `/p/x/v9.9/...` is a wrong
URL, and quietly serving current under an address that says 2.0 would be a
worse answer than saying it doesn't exist. A project with no `_versions.yml`
has no versions at all, so any version in its URL is a 404 by the same rule,
and every response for it is the response it always was -- plus one key,
`versions: null`, which is how the frontend knows not to render a switcher."""

from pathlib import Path

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field
from fastapi.responses import FileResponse, RedirectResponse, Response

from app.services import (
    calendar_feed,
    demo,
    categories_store,
    content_assets,
    doc_chat,
    content_versions,
    export_single,
    glossary,
    image_sizes,
    login_throttle,
    page_feedback_store,
    page_views,
    pages_store,
    preview_links_store,
    project_export,
    project_password,
    projects_store,
    site_branding,
    site_languages,
    changelog,
    page_relations,
    search_stats,
    site_search,
    snippets,
    visibility,
    webhooks,
)
from app.services.client_address import client_address
from app.services.same_origin import is_same_origin
from app.settings import settings

router = APIRouter(prefix="/api/public", tags=["public"])

_LANG_QUERY = Query(default=None, max_length=8, description="Content language; defaults to the site's first one.")
_VERSION_QUERY = Query(
    default=None,
    max_length=40,
    description="Documentation version; defaults to the project's own default version. 404 if unknown.",
)


def _language(lang: str | None) -> str:
    """The language to actually serve: the requested one when this instance
    has it configured, its default otherwise ('' when it has none)."""
    if lang and lang in site_languages.languages():
        return lang
    return site_languages.default_language()


def _visible_project(project_slug: str, language: str, request: Request | None) -> dict:
    """The project, or the same 404 as for a slug that never existed -- for a
    private project and a reader who is not signed in, too (see
    services/visibility.py: a stranger must not even learn it exists)."""
    project = projects_store.get_project_by_slug(project_slug, language)
    if not visibility.can_see(project, request):
        if project is not None and project_password.is_set(project_slug):
            raise HTTPException(status_code=401, detail="project_password_required")
        raise HTTPException(status_code=404, detail="Project not found.")
    return project


def _version(project_slug: str, version: str | None) -> str:
    """The version to actually serve. '' for an unversioned project, which
    is exactly what its index rows hold, so every query below reduces to the
    one it ran before versions existed."""
    if not version:
        return content_versions.default_version(project_slug)
    if version not in content_versions.version_ids(project_slug):
        raise HTTPException(status_code=404, detail="Version not found.")
    return version


def _versions_payload(project_slug: str, selected: str, available: list[str] | None = None) -> dict | None:
    """What the reader-facing version switcher is built from, or None for an
    unversioned project -- which is what tells the frontend there is no
    switcher, no banner and no version segment for this project.

    `available` is which versions the thing currently being read exists in
    (this page's slug, this category's slug), or None for "all of them", as
    on a project's landing page. It is what lets the switcher stay on the
    same page when the target version has it and fall back to that version's
    home when it doesn't, instead of finding out by 404-ing the reader."""
    document = content_versions.read_versions(project_slug)
    if document is None:
        return None
    return {
        "current_id": content_versions.CURRENT_ID,
        "current_label": document["current_label"],
        "default": document["default"],
        "selected": selected,
        "is_frozen": content_versions.is_frozen(project_slug, selected),
        "frozen": document["versions"],
        "available": available,
    }


class ProjectPasswordIn(BaseModel):
    password: str = Field(max_length=200)


@router.post(
    "/projects/{project_slug}/open",
    summary="Open a private project with its password",
    description="For a private project that has one (services/project_password.py). The session cookie remembers "
    "it until the password changes. 403 for a wrong password, 429 after too many; 404 for every project that "
    "has no password, whether it exists or not.",
)
def public_open_project(project_slug: str, body: ProjectPasswordIn, request: Request):
    if not is_same_origin(request):
        raise HTTPException(status_code=403, detail="cross_site_request")
    if not project_password.is_set(project_slug):
        raise HTTPException(status_code=404, detail="Project not found.")
    # Counted like a sign-in (services/login_throttle.py), against a name no
    # account can have.
    address, name = client_address(request), f"(project) {project_slug}"
    wait = login_throttle.retry_after(address, name)
    if wait:
        raise HTTPException(status_code=429, detail="too_many_attempts", headers={"Retry-After": str(wait)})
    if not project_password.open_with(project_slug, body.password, request):
        login_throttle.record_failure(address, name)
        raise HTTPException(status_code=403, detail="wrong_password")
    login_throttle.record_success(name)
    return {"ok": True}


class PageViewIn(BaseModel):
    project: str = Field(max_length=200)
    page: str = Field(max_length=200)
    language: str = Field(default="", max_length=20)


@router.post(
    "/page-view",
    summary="Count that a page was opened",
    description="One number per page, language and day; never who (services/page_views.py). Counts nothing "
    "unless PAGE_VIEWS=on, for signed-in accounts, private projects, or a browser that asks not to be tracked.",
)
def public_page_view(body: PageViewIn, request: Request):
    if not page_views.is_enabled() or visibility.signed_in(request):
        return {"counted": False}
    if request.headers.get("dnt") == "1" or request.headers.get("sec-gpc") == "1":
        return {"counted": False}
    project = projects_store.get_project_by_slug(body.project)
    if project is None or project.get("private") or page_views.rate_limited(_client_key(request)):
        return {"counted": False}
    language = _language(body.language or None)
    page = pages_store.resolve_page(
        project["id"], body.page, language, published_only=True, version=content_versions.default_version(body.project)
    )
    if page is None:
        return {"counted": False}
    page_views.record(project["slug"], page["slug"], page["language"])
    return {"counted": True}


@router.get("/projects")
def public_list_projects(request: Request, lang: str | None = _LANG_QUERY):
    return {
        "projects": projects_store.list_projects(
            _language(lang), published_only=True, include_private=visibility.signed_in(request)
        )
    }


def _subtree_counts(categories: list[dict], language: str) -> dict[str, int]:
    """Published pages in each category and everything under it, by slug."""
    own = {
        c["slug"]: len(pages_store.list_pages(c["id"], published_only=True, language=language)) for c in categories
    }
    totals = dict(own)
    for c in categories:
        for parent in categories_store.ancestors(categories, c["slug"]):
            totals[parent["slug"]] += own[c["slug"]]
    return totals


@router.get("/projects/{project_slug}")
def public_get_project(
    request: Request, project_slug: str, lang: str | None = _LANG_QUERY, version: str | None = _VERSION_QUERY
):
    language = _language(lang)
    project = _visible_project(project_slug, language, request)
    resolved = _version(project_slug, version)
    categories = categories_store.list_categories(project["id"], language, resolved)
    # Only categories that actually have at least one published page are
    # worth showing -- an empty category tile the admin hasn't filled in
    # yet would just be a dead end for a visitor. A category whose pages
    # only exist in the fallback language still counts: those pages are
    # readable, and list_pages() marks them.
    #
    # Only the top level gets a tile; a subcategory is reached through its
    # parent's page. A parent counts everything under it, so a section that
    # holds nothing but subsections still gets its tile.
    counts = _subtree_counts(categories, language)
    visible = [
        {**c, "page_count": counts[c["slug"]]}
        for c in categories
        if not c.get("parent") and counts[c["slug"]]
    ]
    return {"project": project, "categories": visible, "versions": _versions_payload(project_slug, resolved)}


@router.get(
    "/projects/{project_slug}/nav",
    summary="A project's whole published structure in one response",
    description="Ordered categories, each with its ordered published pages -- what the docs sidebar, the "
    "previous/next links and the category listing are all built from. One query for the categories and one "
    "for all of the project's pages, however many categories there are -- this is on the path of every "
    "single page view.",
)
def public_get_project_nav(
    request: Request, project_slug: str, lang: str | None = _LANG_QUERY, version: str | None = _VERSION_QUERY
):
    language = _language(lang)
    project = _visible_project(project_slug, language, request)
    resolved = _version(project_slug, version)
    versions = _versions_payload(project_slug, resolved)

    pages_by_category: dict[int, list[dict]] = {}
    # One entry per page, never one per translation: `language` says which
    # one this entry actually is and `fallback` whether that is the reader's
    # own -- the sidebar lists such a page normally (it is readable) and
    # marks it, rather than hiding it or pretending it is translated.
    for page in pages_store.list_project_pages(project["id"], published_only=True, language=language, version=resolved):
        pages_by_category.setdefault(page["category_id"], []).append(
            {
                "id": page["id"],
                "title": page["title"],
                "slug": page["slug"],
                "sort_order": page["sort_order"],
                "language": page["language"],
                "fallback": page["fallback"],
                "status": page["status"],
            }
        )

    # A category with nothing published in it stays here with an empty page
    # list, rather than being dropped the way public_get_project drops it
    # from its tiles. The sidebar is the reader's map of the whole project,
    # so "this section exists but is empty" has to be something its renderer
    # can see and decide about -- a response that already removed the
    # category silently takes that decision away from every consumer.
    # Which versions each category exists in, so the switcher can decide
    # between staying on the category the reader is on and falling back to
    # the version's home -- one query for the whole project, and only for a
    # project that HAS versions: an unversioned project's nav response is
    # exactly the response it always was, key for key.
    availability = categories_store.category_versions(project["id"]) if versions else {}
    return {
        "project": project,
        "categories": [
            {
                **c,
                "pages": pages_by_category.get(c["id"], []),
                **({"available_versions": availability.get(c["slug"], [])} if versions else {}),
            }
            # Reading order -- each category followed by its subcategories --
            # with a `depth` and the `parent` slug, so the sidebar can draw
            # the tree and every previous/next walk over this list reads the
            # project the way the sidebar shows it.
            for c in categories_store.tree_order(categories_store.list_categories(project["id"], language, resolved))
        ],
        "versions": versions,
    }


_BOOK_MAX_PAGES = 1000


@router.get(
    "/projects/{project_slug}/book",
    summary="A whole project (or one category) in reading order, for printing as one document",
    description="Every published page of one version, in the reader's language, in the sidebar's order, with "
    "its Markdown -- snippets and variables filled in, as on the page itself. What the print view renders and "
    "the browser saves as PDF. `category` narrows it to one category.",
)
def public_get_book(
    request: Request,
    project_slug: str,
    lang: str | None = _LANG_QUERY,
    version: str | None = _VERSION_QUERY,
    category: str | None = Query(default=None, max_length=200),
):
    language = _language(lang)
    project = _visible_project(project_slug, language, request)
    resolved = _version(project_slug, version)
    every = categories_store.list_categories(project["id"], language, resolved)
    categories = categories_store.tree_order(every)
    if category:
        # The category and everything under it -- printing a section prints
        # its subsections too, at depths counted from it.
        top = next((c for c in categories if c["slug"] == category), None)
        if top is None:
            raise HTTPException(status_code=404, detail="Category not found.")
        categories = [top] + categories_store.descendants(every, category)
        categories = [{**c, "depth": c["depth"] - top["depth"]} for c in categories]

    listed = pages_store.list_project_pages(project["id"], published_only=True, language=language, version=resolved)
    by_category: dict[int, list[dict]] = {}
    for entry in listed[:_BOOK_MAX_PAGES]:
        by_category.setdefault(entry["category_id"], []).append(entry)

    chapters = []
    for c in categories:
        pages = []
        for entry in by_category.get(c["id"], []):
            page = pages_store.get_page(entry["id"])
            if page is None or not page["published"]:
                continue
            pages.append({
                "title": page["title"],
                "slug": page["slug"],
                "language": page["language"],
                "version": page["version"],
                "fallback": entry.get("fallback", False),
                "markdown_content": snippets.resolve(page["markdown_content"], project_slug, page["version"], page["language"]),
            })
        if pages:
            chapters.append(
                {"name": c["name"], "slug": c["slug"], "icon": c.get("icon", ""), "depth": c["depth"], "pages": pages}
            )
    return {"project": project, "versions": _versions_payload(project_slug, resolved), "categories": chapters}


@router.get(
    "/projects/{project_slug}/glossary",
    summary="A project's glossary: its terms and the site's, sorted",
    description="What the tooltips on its pages and the glossary page show (services/glossary.py), in the "
    "reader's language, for one version.",
)
def public_glossary(
    request: Request, project_slug: str, lang: str | None = _LANG_QUERY, version: str | None = _VERSION_QUERY
):
    language = _language(lang)
    _visible_project(project_slug, language, request)
    resolved = _version(project_slug, version)
    return {"terms": glossary.terms(project_slug, resolved, language)}


_EXPORTS = {
    "epub": (project_export.epub, "application/epub+zip", ".epub"),
    "markdown": (project_export.markdown_zip, "application/zip", "-markdown.zip"),
    "word": (
        export_single.word_file, "application/vnd.openxmlformats-officedocument.wordprocessingml.document", ".docx",
    ),
    "html": (export_single.html_file, "text/html; charset=utf-8", ".html"),
}


@router.get(
    "/projects/{project_slug}/export/{kind}",
    summary="A whole project as EPUB, Word, one HTML file or a zip of Markdown files",
    description="What the print view holds -- every published page of one version, in the reader's language, "
    "in the sidebar's order, snippets filled in -- as a file to take away: `epub` for an e-reader, `markdown` "
    "for another tool, `word` and `html` as one file (services/export_single.py).",
)
def public_export_project(
    request: Request,
    project_slug: str,
    kind: str,
    lang: str | None = _LANG_QUERY,
    version: str | None = _VERSION_QUERY,
):
    if kind not in _EXPORTS:
        raise HTTPException(status_code=404, detail="Unknown export format.")
    language = _language(lang)
    project = _visible_project(project_slug, language, request)
    resolved = _version(project_slug, version)
    build, media_type, extension = _EXPORTS[kind]
    data, pages = build(project, language, resolved)
    if not pages:
        raise HTTPException(status_code=404, detail="This project has no published pages to export.")
    name = project_export.file_name(project, resolved, extension)
    return Response(
        content=data,
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{name}"',
            # A private project's file is for whoever asked, never for a cache.
            "Cache-Control": "private, no-store" if project.get("private") else "public, max-age=300",
        },
    )


@router.get("/projects/{project_slug}/categories/{category_slug}")
def public_get_category(
    request: Request,
    project_slug: str, category_slug: str, lang: str | None = _LANG_QUERY, version: str | None = _VERSION_QUERY
):
    language = _language(lang)
    project = _visible_project(project_slug, language, request)
    resolved = _version(project_slug, version)
    category = categories_store.get_category_by_slug(project["id"], category_slug, language, resolved)
    if category is None:
        raise HTTPException(status_code=404, detail="Category not found.")
    pages = pages_store.list_pages(category["id"], published_only=True, language=language)
    every = categories_store.list_categories(project["id"], language, resolved)
    counts = _subtree_counts(every, language)
    return {
        "project": project,
        "category": category,
        # The breadcrumb above it, outermost first, and the tiles below it --
        # the same "only what leads somewhere" rule as the project's tiles.
        "parents": [{"name": c["name"], "slug": c["slug"]} for c in categories_store.ancestors(every, category_slug)],
        "subcategories": [
            {**c, "page_count": counts[c["slug"]]}
            for c in every
            if c.get("parent") == category_slug and counts[c["slug"]]
        ],
        "versions": _versions_payload(
            project_slug, resolved, categories_store.category_versions(project["id"]).get(category_slug, [])
        ),
        "pages": [
            {"id": p["id"], "title": p["title"], "slug": p["slug"], "language": p["language"], "fallback": p["fallback"]}
            for p in pages
        ],
    }


@router.get(
    "/projects/{project_slug}/pages/{page_slug}",
    summary="One published page, in the requested content language",
    description="Answers with the requested language's version when there is one, and with the best other one "
    "there is as a FALLBACK when there isn't (the site's default language first) -- 200 either way, with "
    "`page.fallback` true and `page.language` naming what was actually served, so the reader gets the page "
    "plus an honest notice instead of a 404 over a translation nobody has written yet.",
)
def public_get_page(
    request: Request,
    project_slug: str, page_slug: str, lang: str | None = _LANG_QUERY, version: str | None = _VERSION_QUERY
):
    language = _language(lang)
    project = _visible_project(project_slug, language, request)
    resolved = _version(project_slug, version)
    # published_only, not a published check on the result: an unfinished
    # draft in the reader's own language must not shadow the published
    # version they could be reading instead (see resolve_page).
    page = pages_store.resolve_page(project["id"], page_slug, language, published_only=True, version=resolved)
    if page is None:
        # A page that was renamed: answer with the new address, which fetch()
        # follows on its own -- the app then sees a page whose slug is not
        # the one in its URL and corrects the URL (PublicPage.tsx).
        target = pages_store.moved_to(project, page_slug, resolved)
        if target and pages_store.resolve_page(project["id"], target, language, published_only=True, version=resolved):
            url = request.url.replace(path=request.url.path.rsplit("/", 1)[0] + "/" + target)
            return RedirectResponse(str(url), status_code=301)
        raise HTTPException(status_code=404, detail="Page not found.")
    category = categories_store.get_category(page["category_id"], language)
    page = snippets.resolve_page(page, project_slug)
    return {
        "project": project,
        "category": category,
        # Snippets and variables filled in (services/snippets.py) -- the
        # reader gets the page, not its template.
        "page": page,
        "image_sizes": image_sizes.for_page(
            page["markdown_content"], project["slug"], page["version"], category["slug"] if category else ""
        ),
        # The date this page's file last changed in the content repo -- ""
        # when there is no repo, no commit for it, or nothing knowable, in
        # which case the page simply carries no such line.
        #
        # A DATE and nothing else, and that is the whole of what the public
        # side says about the history. The full record -- who, when, why, and
        # the diff -- exists and is worth having, but the content repo is
        # private and its commit messages and author names are its own
        # business; they stay behind the admin login (see
        # routers/admin_content.py's page-history routes).
        #
        # Cut to YYYY-MM-DD here rather than downstream, so the response can
        # never carry the exact minute of a commit either.
        "last_updated": pages_store.last_updated(project["slug"], category["slug"] if category else "", page)[:10],
        # Only the versions this page is actually PUBLISHED in count as
        # somewhere the switcher may send a reader -- a draft of it in
        # another version is not a page they can read.
        "versions": _versions_payload(
            project_slug, resolved, pages_store.page_versions(project["id"], page_slug, published_only=True)
        ),
    }


class ChatIn(BaseModel):
    question: str
    # Where the reader is standing. Both optional: a question asked from the
    # home page searches everything, one asked inside a project's v2.0 docs
    # is answered out of exactly those.
    project: str = ""
    version: str = ""


@router.post(
    "/chat",
    summary="Ask the documentation a question",
    description="Searches the published pages the reader can see, hands the best few to the model the "
    "operator configured, and answers with its reply plus the pages it was given. Off (503) unless that "
    "model is configured -- DocuWaves ships none and calls nothing by default. Rate limited per address, "
    "because this endpoint is public and spends the operator's budget. Nothing is stored: no conversation "
    "table, no question log.",
)
def public_chat(body: ChatIn, request: Request, lang: str | None = _LANG_QUERY):
    if not doc_chat.is_enabled():
        raise HTTPException(status_code=503, detail="chat_not_configured")
    if doc_chat.rate_limited(_client_key(request)):
        raise HTTPException(status_code=429, detail="too_many_questions")
    question = body.question.strip()
    if not question:
        raise HTTPException(status_code=400, detail="empty_question")
    with doc_chat.answer_slot() as got_slot:
        if not got_slot:
            raise HTTPException(status_code=503, detail="chat_busy", headers={"Retry-After": "10"})
        try:
            return doc_chat.ask(
                question, _language(lang), body.project.strip(), body.version.strip(),
                include_private=visibility.signed_in(request),
            )
        except doc_chat.ChatError as exc:
            # The reason is a short token the frontend turns into a sentence in
            # the reader's own language; the provider's own error text stays in
            # the log, where the operator will look. A reader cannot act on
            # "429 from api.example.com" and it is not theirs to see.
            raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get(
    "/preview/{token}",
    summary="One page behind a preview link, published or not",
    description="The ONLY endpoint in this app that answers with an unpublished page to a caller with no "
    "session, and it does so for exactly one page: the one its token names. It reads nothing else -- no "
    "navigation, no sibling pages, no search, no other draft in the same category -- so a leaked link "
    "exposes the page it was made for and nothing beyond it. An unknown, revoked or expired token is one "
    "and the same 404, so whoever holds a dead link learns only that it is dead.",
)
def public_preview(token: str):
    link = preview_links_store.verify(token)
    if link is None:
        raise HTTPException(status_code=404, detail="This preview link is not valid, or has expired.")
    project = projects_store.get_project_by_slug(link["project_slug"], link["language"])
    if project is None:
        raise HTTPException(status_code=404, detail="Page not found.")
    # By slug and EXACT language, with no published filter and no language
    # fallback. Both of those are reader conveniences on the public site;
    # here they would be wrong. The link was made while looking at one
    # translation of one page, and that is the text somebody was asked to
    # read -- quietly serving a different language's version of it would be
    # showing them something nobody sent them.
    page = pages_store.get_page_by_slug(project["id"], link["page_slug"], link["language"], link["version"])
    if page is None:
        # The page was renamed (its slug moved) or deleted after the link was
        # made. Same 404 as a bad token: there is nothing here to show.
        raise HTTPException(status_code=404, detail="This preview link no longer points at a page.")
    category = categories_store.get_category(page["category_id"], link["language"])
    return {
        "project": project,
        "category": category,
        # mark_missing: whoever reads a preview is who can still fix it.
        "page": snippets.resolve_page(page, link["project_slug"], mark_missing=True),
        # So the page can say how long it is readable for, rather than
        # simply stopping one day with a 404 the reader has to guess at.
        "expires_at": link["expires_at"],
    }


def _allow_widget(request: Request, response: Response) -> None:
    """Let the embeddable search widget (frontend/public/widget.js) read the
    answer from another site, as SEARCH_WIDGET_ORIGINS allows.

    Never with credentials: the header is "*" or one named origin, and
    Access-Control-Allow-Credentials is never sent, so a browser only hands
    another site the answer to a request WITHOUT the reader's cookies -- what
    an anonymous reader may see anyway. A GET with no custom headers needs
    no preflight, so no OPTIONS route either."""
    allowed = settings.search_widget_origins
    origin = request.headers.get("origin", "")
    if not origin or allowed.lower() in ("", "off"):
        return
    if allowed == "*":
        response.headers["Access-Control-Allow-Origin"] = "*"
        return
    response.headers["Vary"] = "Origin"
    if origin in {o.strip().rstrip("/") for o in allowed.split(",") if o.strip()}:
        response.headers["Access-Control-Allow-Origin"] = origin


@router.get(
    "/search",
    summary="Full-text search across published pages",
    description="Scoped to ONE documentation version per project: the one being read when `project` and "
    "`version` name it (the reader is inside a version, so that is the set of docs their results have to come "
    "from), otherwise each project's own default version -- never the same page once per release. `project` "
    "is a project slug; both are ignored for an unversioned project, whose pages are the only pages it has.",
)
def public_search(
    request: Request,
    response: Response,
    q: str = Query(..., min_length=1, max_length=200),
    lang: str | None = _LANG_QUERY,
    project: str | None = Query(default=None, max_length=200, description="Project slug to scope the search to."),
    version: str | None = _VERSION_QUERY,
    record: bool = Query(
        default=False,
        description="Count this search for the gaps radar when it finds nothing. Sent by the results page only, "
        "never by search-as-you-type (services/search_gaps.py).",
    ),
    offset: int = Query(default=0, ge=0, le=500, description="Skip this many hits, to load more of them."),
):
    _allow_widget(request, response)
    project_id: int | None = None
    resolved: str | None = None
    private_scope = False
    if project:
        row = projects_store.get_project_by_slug(project)
        if not visibility.can_see(row, request):
            row = None
        # A stale or wrong project/version narrows to nothing rather than
        # silently widening back out to a global search: the reader asked
        # for one project's docs.
        if row is None:
            return {"results": [], "corrected": None, "terms": [], "more": False}
        project_id = row["id"]
        private_scope = bool(row.get("private"))
        resolved = _version(project, version)
    language = _language(lang)
    include_private = visibility.signed_in(request)
    return site_search.run(
        # Inside a private project that got this far, its own pages.
        q, language, project_id, resolved, include_private or private_scope, offset=offset, finished=record,
        # Not for a signed-in account or a private project -- see
        # services/search_gaps.py.
        count_for=None if include_private or private_scope else (project or "", _client_key(request)),
    )


class SearchPickedIn(BaseModel):
    q: str = Field(min_length=1, max_length=200)
    project: str = Field(default="", max_length=200)
    language: str = Field(default="", max_length=20)


@router.post(
    "/search/picked",
    summary="Count a search that led to a page",
    description="Sent when a reader opens a hit of the search-as-you-type box, which is not counted while typing: "
    "the words that worked, never who typed them or what was opened (services/search_stats.py).",
)
def public_search_picked(body: SearchPickedIn, request: Request):
    row = projects_store.get_project_by_slug(body.project) if body.project else None
    if visibility.signed_in(request) or (body.project and (row is None or row.get("private"))):
        return {"counted": False}
    return {"counted": search_stats.record(body.q, _language(body.language or None), body.project, _client_key(request))}


@router.get("/search/popular", summary="What others searched for lately, to offer before somebody types")
def public_popular_searches(lang: str | None = _LANG_QUERY):
    return {"queries": search_stats.popular(_language(lang))}


@router.get(
    "/index",
    summary="Every page a reader can open, from A to Z, with its tags",
    description="Default version of each project, the reader's language, published pages only. `project` narrows "
    "it to one project (`version` to one of its versions).",
)
def public_index(
    request: Request,
    lang: str | None = _LANG_QUERY,
    project: str | None = Query(default=None, max_length=200),
    version: str | None = _VERSION_QUERY,
):
    project_id = resolved = None
    if project:
        row = projects_store.get_project_by_slug(project)
        if not visibility.can_see(row, request):
            raise HTTPException(status_code=404, detail="Project not found.")
        project_id, resolved = row["id"], _version(project, version)
    return {"pages": page_relations.index(
        _language(lang), project_id, resolved, project_id is not None or visibility.signed_in(request)
    )}


@router.get(
    "/projects/{project_slug}/pages/{page_slug}/related",
    summary="Pages about the same thing, and pages that link here",
    description="From tags, links and titles (services/page_relations.py). A private project's pages only for "
    "a signed-in reader.",
)
def public_related(
    project_slug: str, page_slug: str, request: Request, lang: str | None = _LANG_QUERY,
    version: str | None = _VERSION_QUERY,
):
    project = projects_store.get_project_by_slug(project_slug)
    if not visibility.can_see(project, request):
        raise HTTPException(status_code=404, detail="Project not found.")
    return page_relations.of_page(
        project, page_slug, _language(lang), _version(project_slug, version) or "", visibility.signed_in(request)
    )


@router.get(
    "/changelog",
    summary="Recently published and updated pages",
    description="Newest first, from the content repo's history: a page that went live (`new`) or whose title "
    "or text changed while published (`updated`). Default version of each project, the reader's language, "
    "published pages only; no authors or commit messages. `project` narrows it to one project.",
)
def public_changelog(
    request: Request,
    lang: str | None = _LANG_QUERY,
    project: str | None = Query(default=None, max_length=200),
):
    return {
        "entries": changelog.entries(_language(lang), project or "", include_private=visibility.signed_in(request))
    }


@router.get(
    "/site",
    summary="This instance's branding",
    description="Name, tagline, logo/favicon URLs, accent colour and footer, read from content/_site.yml in "
    "the content repo (see docs/appearance/branding-this-instance.md). Every field is filled in with a default, so a "
    "missing, empty or malformed _site.yml answers exactly like an unbranded instance rather than failing.",
)
def public_get_site():
    # The chat's status rides along with the branding rather than having its
    # own endpoint: the branding is fetched once for the whole app anyway,
    # and a floating button that appears half a second after the page would
    # be a worse answer than one extra key here. It carries no key and no
    # secret -- whether the feature is on, and which model answers, which is
    # what a reader is entitled to know before typing a question into it.
    #
    # `sign_in`: whether the header offers "Sign in" -- only when there is
    # something to sign in FOR, so a purely public site stays without one.
    # It says that private docs exist, never which (services/visibility.py).
    return {
        **site_branding.read_branding(),
        "chat": doc_chat.public_status(),
        "sign_in": bool(visibility.private_project_ids()) or demo.is_enabled(),
        "demo": demo.public_status(),
        # So that a page sends nothing at all where nothing is counted.
        "page_views": page_views.is_enabled(),
    }


@router.get(
    "/assets/{project_slug}/{asset_path:path}",
    summary="Serve an image from a project's content directory",
    description="Images live in the content repo next to the Markdown that uses them (see "
    "docs/the-content-repository/the-file-layout.md). `asset_path` is relative to the project's own directory -- the frontend "
    "resolves a page's relative Markdown src against the page's directory first, so `../assets/x.png` on a "
    "page arrives here as `assets/x.png`. A project's or category's cover image (`image_url` on those "
    "objects) is served from here too, resolved the same way and by the same code.",
)
def public_get_asset(request: Request, project_slug: str, asset_path: str):
    """Unlike every other route in this router there's no published= filter,
    and that's deliberate: assets aren't secret, only PAGES are. Gating an
    image on whether some page happens to reference it from a draft would
    mean an author couldn't see their own image in the editor preview, while
    protecting nothing -- the file is already in the content repo, which is
    the thing anyone with repo access can read anyway.

    A PRIVATE project's files are the exception: its screenshots are its
    content, so they follow its visibility (services/visibility.py). The
    editor preview still sees them -- its requests carry the session."""
    owner = projects_store.get_project_by_slug(project_slug)
    if owner is not None and not visibility.can_see(owner, request):
        raise HTTPException(status_code=404, detail="Asset not found.")
    path = content_assets.resolve_asset(project_slug, asset_path)
    if path is None:
        # One 404 for missing / wrong type / outside the project / no such
        # project -- a 403 on the traversal cases would confirm what's there.
        raise HTTPException(status_code=404, detail="Asset not found.")
    return _asset_response(path)


@router.get(
    "/site/assets/{asset_path:path}",
    summary="Serve a branding image (logo, dark logo, favicon)",
    description="The instance's own images, from content/_site/ in the content repo. Same containment, "
    "allowed-type and SVG rules as a project's images -- literally the same resolver and the same response "
    "builder, with `_site` in the place of a project slug.",
)
def public_get_site_asset(asset_path: str):
    path = site_branding.resolve_site_asset(asset_path)
    if path is None:
        raise HTTPException(status_code=404, detail="Asset not found.")
    return _asset_response(path)


def _asset_response(path: Path) -> FileResponse:
    """The one place an image from the content repo becomes a response --
    shared by the project and branding endpoints above so a `_site/` image
    can't end up with weaker headers than a page's image (or the other way
    round) after someone edits one of the two."""
    content_type = content_assets.content_type_for(path)
    headers = {
        "X-Content-Type-Options": "nosniff",
        # Not `immutable`: an author can replace an image under the same
        # filename in the next commit, and a visitor holding a year-long
        # cached copy would never see the corrected screenshot.
        "Cache-Control": "public, max-age=300",
    }
    if content_type == "image/svg+xml":
        # SVG is XML that can carry <script>/event handlers, and it's served
        # from this app's own origin. Uploads are screened for exactly that
        # (content_assets.rejection_reason), but a file committed straight
        # into the content repo by hand never passed through the uploader --
        # this header is what makes such a file inert regardless.
        headers["Content-Security-Policy"] = "default-src 'none'; style-src 'unsafe-inline'"

    return FileResponse(path, media_type=content_type, headers=headers)


# ---- Reader feedback ----
#
# Anonymous by design: /api/public/ is exempt from the auth guard, and this
# endpoint stores no identifier of any kind (see page_feedback_store). What
# stops it being a write-anything endpoint is that the page has to exist and
# be published -- votes for made-up slugs are refused rather than accumulated
# -- plus a per-address counter that lives in memory and forgets by itself.


class FeedbackIn(BaseModel):
    project: str
    page: str
    helpful: bool
    language: str = ""
    version: str = ""


def _client_key(request: Request) -> str:
    """Whoever is calling, as well as this app can tell behind a proxy. Used
    only to count questions and votes per minute, never stored."""
    return client_address(request)


@router.post("/feedback", summary="Record a 'was this page helpful?' answer")
def public_feedback(body: FeedbackIn, request: Request):
    if page_feedback_store.rate_limited(_client_key(request)):
        raise HTTPException(status_code=429, detail="Too many votes just now. Try again in a minute.")

    language = _language(body.language or None)
    project = projects_store.get_project_by_slug(body.project, language)
    if not visibility.can_see(project, request):
        raise HTTPException(status_code=404, detail="Project not found.")
    resolved = _version(body.project, body.version or None)
    # published_only: a vote is a reader's vote, and a reader can only have
    # been looking at a published page.
    page = pages_store.resolve_page(project["id"], body.page, language, published_only=True, version=resolved)
    if page is None:
        raise HTTPException(status_code=404, detail="Page not found.")

    vote_id = page_feedback_store.record(project["slug"], page["slug"], body.helpful, language, resolved or "")
    # No counts in the answer, on purpose: showing a reader the running score
    # turns a question about the page into a poll, and the next reader's
    # answer stops being their own. The id and key are what lets this
    # browser add its note to this vote, and only to this one.
    if not settings.feedback_comments:
        if not body.helpful:
            webhooks.notify_feedback(page, project, False, "")
        return {"recorded": True}
    return {"recorded": True, "id": vote_id, "key": page_feedback_store.comment_key(vote_id)}


class FeedbackCommentIn(BaseModel):
    id: int
    key: str = Field(max_length=64)
    comment: str = Field(max_length=4000)


@router.post("/feedback/comment", summary="Add the reader's optional note to the vote just cast")
def public_feedback_comment(body: FeedbackCommentIn, request: Request):
    if not settings.feedback_comments:
        raise HTTPException(status_code=404, detail="Notes are switched off.")
    if page_feedback_store.rate_limited(_client_key(request)):
        raise HTTPException(status_code=429, detail="Too many votes just now. Try again in a minute.")
    if not page_feedback_store.add_comment(body.id, body.key, body.comment):
        raise HTTPException(status_code=409, detail="This note cannot be added (any more).")
    vote = page_feedback_store.vote(body.id)
    project = projects_store.get_project_by_slug(vote["project_slug"], vote["language"]) if vote else None
    page = project and pages_store.resolve_page(
        project["id"], vote["page_slug"], vote["language"], published_only=True, version=vote["version"]
    )
    if page:
        webhooks.notify_feedback(page, project, bool(vote["helpful"]), vote["comment"])
    return {"recorded": True}


@router.get(
    "/calendar/{key}.ics",
    summary="An account's calendar of planned publications, expiring pages and due reviews",
    description="The address is the key (services/calendar_feed.py). 404 for a wrong or outdated one.",
)
def calendar(key: str):
    if calendar_feed.account_of(key) is None:
        raise HTTPException(status_code=404, detail="There is no such calendar.")
    return Response(
        calendar_feed.render(),
        media_type="text/calendar; charset=utf-8",
        headers={"Cache-Control": "private, max-age=900", "X-Robots-Tag": "noindex"},
    )
