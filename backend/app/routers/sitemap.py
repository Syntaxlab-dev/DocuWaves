# GET and HEAD: FastAPI's @get registers only GET, unlike a plain Starlette
# route, so HEAD answered 405 everywhere. Crawlers HEAD a sitemap before
# fetching it and uptime monitors default to HEAD, and a 405 reads as a
# broken endpoint rather than a healthy one.
"""The two files a crawler looks for before it looks at anything else:
/sitemap.xml and /robots.txt.

Both sit at the site ROOT rather than under /api/public/*, because that is
the only place either is ever fetched from -- a sitemap at another address
is a sitemap nothing reads. They are registered before main.py's catch-all
SPA route, so `/sitemap.xml` answers with XML instead of the app shell (and
without them it would 404 outright: main.py's scanner-path rule already
refuses to hand HTML to anything asking for a `.xml`).

What the sitemap contains, and why:

- The DEFAULT version of each project only. Every other version is either
  canonicalized onto the default one or marked noindex (see services/seo.py)
  -- listing them here would be inviting a crawler to index exactly the
  pages that were just told not to be indexed.
- Every published page, plus the pages a reader navigates through to reach
  them: the home page, each project's landing page, and each category that
  has something published in it. Those are real, indexable pages that
  readers land on and link to; a sitemap that omitted them would leave the
  site's own structure to be discovered by luck.
- Nothing unpublished. The one query this is built on filters on
  published (pages_store.published_variants), so a draft cannot appear here
  by any path -- this file is public, and a leaked slug is a leaked page.
- One URL per configured language, because on a multilingual instance every
  one of those addresses serves the page (with a fallback notice when there
  is no translation yet, never a 404), and each carries the `lastmod` of the
  file that language is actually served from.

Cost. This is a public URL that anything may request at any time, so it is
built for a big instance rather than for the demo one: one query per project
(not per category, not per page), ONE git invocation for every date in the
document (git_content_repo.last_modified_map), and the response is streamed
so a large site is never assembled in memory as one string.
"""

from itertools import islice
from math import ceil
from xml.sax.saxutils import escape

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import PlainTextResponse, StreamingResponse

from app.services import content_versions, git_content_repo, pages_store, projects_store, seo, site_languages
from app.settings import settings

router = APIRouter(tags=["public"])

# The sitemap protocol's own ceiling per file. Above it, /sitemap.xml becomes
# an index of /sitemap-1.xml, /sitemap-2.xml and so on.
_MAX_URLS = 50_000

# Both files are cheap to regenerate and change only when content does. An
# hour keeps a crawler that refetches the sitemap on every crawl from
# rebuilding it each time, and is short enough that a page published this
# morning is in it by lunch.
_CACHE = "public, max-age=3600"


def _url_element(loc: str, lastmod: str, alternates: tuple[tuple[str, str], ...] = ()) -> str:
    """One <url>. `loc` is escaped even though every URL built by seo.py is
    already percent-encoded: this is the file's only writer, and an escape
    that is unnecessary today is the one nobody adds when a raw string
    starts arriving here tomorrow.

    `lastmod` is a plain YYYY-MM-DD -- a valid W3C date, and deliberately
    not the timestamp git holds: the public site never says more than the
    date a page changed (see pages_store.last_updated), and a sitemap
    carrying the exact minute of a commit would say it anyway.

    `alternates` are the same page's addresses in every language, this one
    included -- the hreflang set of the page's own <head>, which a crawler
    then knows without fetching each of them."""
    date = f"    <lastmod>{lastmod}</lastmod>\n" if lastmod else ""
    links = "".join(
        f'    <xhtml:link rel="alternate" hreflang="{escape(code)}" href="{escape(url)}"/>\n' for code, url in alternates
    )
    return f"  <url>\n    <loc>{escape(loc)}</loc>\n{date}{links}  </url>\n"


def _in_every_language(languages: list[str], address, dates):
    """One entry per language for something `address(language)` names, each
    carrying the full set of alternates when there is more than one."""
    urls = [(language, address(language)) for language in languages]
    alternates: tuple[tuple[str, str], ...] = ()
    if len(urls) > 1:
        default = site_languages.default_language()
        alternates = (*urls, ("x-default", dict(urls).get(default, urls[0][1])))
    for language, url in urls:
        yield url, dates(language), alternates


def _languages() -> list[str]:
    """The languages to emit each URL in. `[""]` -- one unprefixed URL per
    page -- on an instance that configured none, which is the whole document
    such an instance had before any of this existed."""
    return site_languages.languages() or [""]


def _project_entries(base: str, project: dict, dates: dict[str, str], languages: list[str]):
    """Every URL for one project, newest-relevant-date first computed for
    the whole project before anything is emitted.

    A category's date is the newest of its pages' and a project's is the
    newest of all of them, because that is what those two pages ARE: a list
    of what is under them, which changes exactly when one of those things
    does. Buffering one project's rows to work that out is what keeps this
    streamable -- memory is bounded by the biggest single project, not by
    the site.

    `languages` is passed in rather than read here: it is the same list for
    the whole document, and asking for it once per URL was measurably the
    most expensive single thing this generator did on a large instance."""
    slug = project["slug"]
    version = content_versions.default_version(slug)
    rows = pages_store.published_variants(project["id"], version)
    if not rows:
        # No published pages means no project tile on the home page and no
        # category worth listing -- the project exists in the repo but has
        # nothing a visitor may read yet.
        return

    # (category slug, page slug) -> the languages it is published in, in the
    # order the query returned them (navigation order).
    pages: dict[tuple[str, str], list[str]] = {}
    # What the author keeps out of search engines (`noindex: true`), in any of
    # its languages: a sitemap must not offer what the page itself takes back.
    hidden = {(row["category_slug"], row["slug"]) for row in rows if row["noindex"]}
    for row in rows:
        pages.setdefault((row["category_slug"], row["slug"]), []).append(row["language"])

    # Per page AND per language, because `/de/...` and `/en/...` are not
    # always the same file: a page with no German translation is served in
    # English at its German address, so the German URL's date is the English
    # file's -- the date of what a reader at that URL actually gets. The
    # resolution is pages_store's own (served_language), not a second guess
    # at it here.
    page_dates: dict[tuple[str, str], dict[str, str]] = {}
    for (category_slug, page_slug), published_in in pages.items():
        per_language = {}
        for language in languages:
            served = pages_store.served_language(published_in, language)
            path = seo.page_file(slug, category_slug, page_slug, served, version)
            per_language[language] = dates.get(path, "")[:10]
        page_dates[(category_slug, page_slug)] = per_language

    category_dates: dict[str, str] = {}
    for (category_slug, _), per_language in page_dates.items():
        category_dates[category_slug] = max(category_dates.get(category_slug, ""), *per_language.values())
    project_date = max(category_dates.values(), default="")

    yield from _in_every_language(
        languages, lambda lang: seo.section_url(base, lang, slug, version, version), lambda _: project_date
    )
    for category_slug, date in category_dates.items():
        yield from _in_every_language(
            languages,
            lambda lang, c=category_slug: seo.section_url(base, lang, slug, version, version, c),
            lambda _, d=date: d,
        )
    for (category_slug, page_slug), per_language in page_dates.items():
        if (category_slug, page_slug) in hidden:
            continue
        yield from _in_every_language(
            languages, lambda lang, p=page_slug: seo.page_url(base, lang, slug, version, version, p), per_language.get
        )


def _entries(base: str):
    # The home page carries no lastmod: it is the project list, and "when
    # did the list of projects last change" is not something anything here
    # knows. A date guessed from somewhere else would be worse than the
    # element simply not being there, which the protocol allows.
    languages = _languages()
    yield from _in_every_language(languages, lambda lang: seo.home_url(base, lang), lambda _: "")
    # One git call for every date in the document, before the first project
    # is touched. Empty on an instance with no content repo configured, in
    # which case the sitemap is a correct document with no lastmod in it.
    dates = git_content_repo.last_modified_map()
    # published_only, matching the public project list: a project with
    # nothing published has no page a crawler could reach, and listing its
    # landing URL would offer a search engine an empty page.
    # Never a private project: crawlers do not sign in (services/visibility.py).
    for project in projects_store.list_projects(published_only=True, include_private=False):
        yield from _project_entries(base, project, dates, languages)


def _document(base: str, part: int = 1):
    yield '<?xml version="1.0" encoding="UTF-8"?>\n'
    yield (
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"'
        + (' xmlns:xhtml="http://www.w3.org/1999/xhtml"' if len(_languages()) > 1 else "")
        + ">\n"
    )
    first = (part - 1) * _MAX_URLS
    for entry in islice(_entries(base), first, first + _MAX_URLS):
        yield _url_element(*entry)
    yield "</urlset>\n"


def _index(base: str, parts: int):
    yield '<?xml version="1.0" encoding="UTF-8"?>\n'
    yield '<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
    for part in range(1, parts + 1):
        yield f"  <sitemap>\n    <loc>{escape(base)}/sitemap-{part}.xml</loc>\n  </sitemap>\n"
    yield "</sitemapindex>\n"


def _parts() -> int:
    """How many files the site needs. From a count of rows first, which is
    never below the truth, so that a normal site is not walked twice."""
    if pages_store.count_published() * max(1, len(_languages())) * 3 < _MAX_URLS:
        return 1
    return max(1, ceil(sum(1 for _ in _entries("")) / _MAX_URLS))


def _xml(document) -> StreamingResponse:
    return StreamingResponse(document, media_type="application/xml", headers={"Cache-Control": _CACHE})


@router.api_route(
    "/sitemap.xml",
    methods=["GET", "HEAD"],
    summary="Every published page, for search engines",
    description="The default version of every project, in every configured content language, with the date "
    "each page's file last changed in the content repo. Drafts and pages marked noindex never appear. An "
    "instance with no content (or no content repo connected at all) answers with a valid document holding just "
    "the home page. Above 50,000 addresses it is an index of /sitemap-1.xml, /sitemap-2.xml, ...",
    response_class=StreamingResponse,
)
def sitemap(request: Request) -> StreamingResponse:
    base = seo.public_base_url(request)
    parts = _parts()
    return _xml(_index(base, parts) if parts > 1 else _document(base))


@router.api_route("/sitemap-{part}.xml", methods=["GET", "HEAD"], include_in_schema=False)
def sitemap_part(part: int, request: Request) -> StreamingResponse:
    parts = _parts()
    if parts == 1 or not 1 <= part <= parts:
        raise HTTPException(status_code=404, detail="Not found.")
    return _xml(_document(seo.public_base_url(request), part))


# `Disallow: /api/` rather than `/api`: the trailing slash keeps it to the
# API and leaves any future path that merely starts with those letters alone.
#
# The search page and the app's 404 are deliberately NOT disallowed here.
# They carry `noindex` in their own <head> (see services/seo.py), and a
# crawler has to be allowed to FETCH a page to see that it says noindex --
# blocking it here would leave those URLs indexable-by-hearsay, which is the
# opposite of what blocking them looks like it does.
# /preview is a draft behind a link somebody shared with a named person. The
# app already answers those URLs with a noindex (seo.parse_route reads them
# as `other`), so this line is the second of two independent statements
# rather than the only one -- and it is the one a crawler reads before it
# ever fetches the page.
# The pictures in the pages are served from under /api/, and an image search
# or a link preview needs to fetch them.
_ROBOTS = """User-agent: *
Allow: /
Allow: /api/public/assets/
Allow: /api/public/site/assets/
Disallow: /admin
Disallow: /preview
Disallow: /api/

Sitemap: {base}/sitemap.xml
"""


# The crawlers that collect text for language models, by the names their
# operators publish. Only asked for with AI_CRAWLERS=off, and only a request:
# one that ignores robots.txt has to be stopped at the proxy.
_AI_CRAWLERS = (
    "GPTBot", "OAI-SearchBot", "ChatGPT-User", "ClaudeBot", "Claude-User", "Claude-SearchBot", "anthropic-ai",
    "Google-Extended", "Applebot-Extended", "PerplexityBot", "Perplexity-User", "CCBot", "Bytespider",
    "Amazonbot", "meta-externalagent", "cohere-ai", "MistralAI-User", "DuckAssistBot", "Diffbot",
)


@router.api_route(
    "/robots.txt",
    methods=["GET", "HEAD"],
    summary="Crawl rules for the public site",
    description="Allows the documentation, keeps crawlers out of the admin area and the API, and points at "
    "/sitemap.xml at this instance's real public address.",
    response_class=PlainTextResponse,
)
def robots(request: Request) -> PlainTextResponse:
    return PlainTextResponse(
        ("" if settings.ai_crawlers else "".join(f"User-agent: {name}\n" for name in _AI_CRAWLERS) + "Disallow: /\n\n")
        + _ROBOTS.format(base=seo.public_base_url(request)),
        media_type="text/plain; charset=utf-8",
        headers={"Cache-Control": _CACHE},
    )
