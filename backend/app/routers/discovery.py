"""Addresses other programs ask a documentation site for: /llms.txt, every
page as Markdown, OpenSearch, oEmbed, a status badge, security.txt.

Root paths, for the same reason as the sitemap: that is where they are
looked for. Registered before main.py's catch-all SPA route.

Private projects follow services/visibility.py like everywhere else. What is
made for machines that never sign in (llms.txt, badges, oEmbed) knows only
public ones; a page as Markdown is also there for a signed-in reader, and then
says no-store.
"""
import html
import re
from datetime import datetime, timedelta, timezone
from urllib.parse import unquote, urlsplit
from xml.sax.saxutils import escape

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import JSONResponse, PlainTextResponse, RedirectResponse, Response, StreamingResponse

from app.services import (
    categories_store,
    changelog,
    content_versions,
    page_markdown,
    pages_store,
    project_export,
    projects_store,
    prose,
    seo,
    site_branding,
    site_languages,
    snippets,
    visibility,
)
from app.settings import settings

router = APIRouter(tags=["public"])

_CACHE = {"Cache-Control": "public, max-age=3600"}
_LANG = Query(default=None, max_length=20)
_GET = ["GET", "HEAD"]


def _language(lang: str | None) -> str:
    return lang if lang and lang in site_languages.languages() else site_languages.default_language()


def _url_language(language: str) -> str:
    return language if site_languages.is_multilingual() else ""


def _public_project(project_slug: str, language: str) -> dict:
    project = projects_store.get_project_by_slug(project_slug, language)
    if project is None or project.get("private"):
        raise HTTPException(status_code=404, detail="Project not found.")
    return project


# ---- llms.txt (https://llmstxt.org) ----


def _site_heading(language: str) -> str:
    branding = site_branding.read_branding()
    name = site_languages.pick(branding["name"], branding["name_i18n"], language)
    tagline = site_languages.pick(branding["tagline"], branding["tagline_i18n"], language)
    return f"# {name}\n" + (f"\n> {tagline}\n" if tagline else "")


def _chapters(project: dict, language: str) -> list[tuple[dict, list[dict]]]:
    version = content_versions.default_version(project["slug"])
    listed = [
        (category, [p for p in pages if not p["meta"].get("noindex")])
        for category, pages in project_export.chapters(project, language, version)
    ]
    return [(category, pages) for category, pages in listed if pages]


def _projects(project_slug: str, language: str) -> list[dict]:
    if project_slug:
        return [_public_project(project_slug, language)]
    return projects_store.list_projects(language, published_only=True, include_private=False)


def _outline(base: str, language: str, projects: list[dict], single: bool):
    if single:
        project = projects[0]
        yield f"# {project['name']}\n" + (f"\n> {project['description']}\n" if project["description"] else "")
    else:
        yield _site_heading(language)
    for project in projects:
        default = content_versions.default_version(project["slug"])
        if not single:
            yield f"\n## {project['name']}\n\n" + (f"{project['description']}\n\n" if project["description"] else "")
        for category, pages in _chapters(project, language):
            if single:
                yield f"\n## {category['name']}\n\n"
            for page in pages:
                url = seo.page_url(base, _url_language(language), project["slug"], default, default, page["slug"])
                about = page["meta"].get("description") or prose.first_paragraph(page["markdown_content"], 160)
                yield f"- [{page['title']}]({url}.md)" + (f": {about}" if about else "") + "\n"


def _full(base: str, language: str, projects: list[dict], single: bool):
    yield f"# {projects[0]['name']}\n" if single else _site_heading(language)
    for project in projects:
        for category, pages in _chapters(project, language):
            for page in pages:
                url = seo.page_url(
                    base, _url_language(language), project["slug"], page["version"], page["version"], page["slug"]
                )
                text = page_markdown.render(page, project["slug"], category["slug"], base, heading="##")
                yield f"\n---\n\nSource: {url}\n\n{text}"


def _llms(request: Request, project_slug: str, lang: str | None, build) -> StreamingResponse:
    if not settings.ai_crawlers:
        raise HTTPException(status_code=404, detail="Not found.")
    language = _language(lang)
    projects = _projects(project_slug, language)
    return StreamingResponse(
        build(seo.public_base_url(request), language, projects, bool(project_slug)),
        media_type="text/plain; charset=utf-8",
        headers=_CACHE,
    )


@router.api_route(
    "/llms.txt",
    methods=_GET,
    summary="The table of contents for language models",
    description="Every public page with one line about it and a link to its Markdown, in the llms.txt format. "
    "404 with AI_CRAWLERS=off. Pages marked noindex are left out.",
)
def llms(request: Request, lang: str | None = _LANG):
    return _llms(request, "", lang, _outline)


@router.api_route("/llms-full.txt", methods=_GET, summary="Every public page in one Markdown file")
def llms_full(request: Request, lang: str | None = _LANG):
    return _llms(request, "", lang, _full)


@router.api_route("/p/{project_slug}/llms.txt", methods=_GET, summary="llms.txt of one project")
def project_llms(project_slug: str, request: Request, lang: str | None = _LANG):
    return _llms(request, project_slug, lang, _outline)


@router.api_route("/p/{project_slug}/llms-full.txt", methods=_GET, summary="One project in one Markdown file")
def project_llms_full(project_slug: str, request: Request, lang: str | None = _LANG):
    return _llms(request, project_slug, lang, _full)


# ---- A page as Markdown ----


def _page_markdown(request: Request, prefix: str, project_slug: str, version: str, page_slug: str) -> Response:
    if prefix and (not site_languages.is_multilingual() or prefix not in site_languages.languages()):
        raise HTTPException(status_code=404, detail="Page not found.")
    language = _language(prefix)
    project = projects_store.get_project_by_slug(project_slug, language)
    if not visibility.can_see(project, request):
        raise HTTPException(status_code=404, detail="Page not found.")
    if version and version not in content_versions.version_ids(project_slug):
        raise HTTPException(status_code=404, detail="Page not found.")
    default = content_versions.default_version(project_slug)
    resolved = version or default
    page = pages_store.resolve_page(project["id"], page_slug, language, published_only=True, version=resolved)
    if page is None:
        target = pages_store.moved_to(project, page_slug, resolved)
        if target and pages_store.resolve_page(project["id"], target, language, published_only=True, version=resolved):
            return RedirectResponse(request.url.path.rsplit("/", 1)[0] + f"/{target}.md", status_code=301)
    category = categories_store.get_category(page["category_id"], language) if page else None
    if page is None or category is None:
        raise HTTPException(status_code=404, detail="Page not found.")
    base = seo.public_base_url(request)
    canonical = seo.page_url(base, prefix, project_slug, resolved, default, page["slug"])
    return PlainTextResponse(
        page_markdown.render(page, project_slug, category["slug"], base),
        media_type="text/markdown; charset=utf-8",
        headers={
            "Cache-Control": "private, no-store" if project.get("private") else "no-cache",
            "Link": f'<{canonical}>; rel="canonical"',
            # The page itself is what belongs in a search result.
            "X-Robots-Tag": "noindex",
        },
    )


@router.api_route("/p/{project_slug}/pages/{page_slug}.md", methods=_GET, summary="A page as Markdown")
def page_as_markdown(project_slug: str, page_slug: str, request: Request):
    return _page_markdown(request, "", project_slug, "", page_slug)


@router.api_route("/p/{project_slug}/{version}/pages/{page_slug}.md", methods=_GET, include_in_schema=False)
def versioned_page_as_markdown(project_slug: str, version: str, page_slug: str, request: Request):
    return _page_markdown(request, "", project_slug, version, page_slug)


@router.api_route("/{prefix}/p/{project_slug}/pages/{page_slug}.md", methods=_GET, include_in_schema=False)
def localized_page_as_markdown(prefix: str, project_slug: str, page_slug: str, request: Request):
    return _page_markdown(request, prefix, project_slug, "", page_slug)


@router.api_route(
    "/{prefix}/p/{project_slug}/{version}/pages/{page_slug}.md", methods=_GET, include_in_schema=False
)
def localized_versioned_page_as_markdown(
    prefix: str, project_slug: str, version: str, page_slug: str, request: Request
):
    return _page_markdown(request, prefix, project_slug, version, page_slug)


# ---- OpenSearch: the site as a search engine in the browser ----


@router.api_route("/opensearch.xml", methods=_GET, summary="Search description, for the browser's address bar")
def opensearch(request: Request, lang: str | None = _LANG):
    language = _language(lang)
    base = seo.public_base_url(request)
    branding = site_branding.read_branding()
    name = site_languages.pick(branding["name"], branding["name_i18n"], language)
    prefix = f"/{language}" if site_languages.is_multilingual() else ""
    icon = seo._absolute(base, branding.get("favicon_url")) or f"{base}/icon-192.png"
    # 16 and 48 characters are the format's own limits for these two.
    body = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<OpenSearchDescription xmlns="http://a9.com/-/spec/opensearch/1.1/">\n'
        f"  <ShortName>{escape(name[:16])}</ShortName>\n"
        f"  <LongName>{escape(name[:48])}</LongName>\n"
        f"  <Description>{escape(name)}</Description>\n"
        "  <InputEncoding>UTF-8</InputEncoding>\n"
        f"  <Image>{escape(icon)}</Image>\n"
        f'  <Url type="text/html" template="{escape(base + prefix)}/search?q={{searchTerms}}"/>\n'
        f'  <Url type="application/x-suggestions+json" template="{escape(base)}/api/public/search/suggestions?'
        f'q={{searchTerms}}&amp;lang={escape(language)}"/>\n'
        "</OpenSearchDescription>\n"
    )
    return Response(body, media_type="application/opensearchdescription+xml", headers=_CACHE)


@router.get("/api/public/search/suggestions", summary="Page titles for a browser's search suggestions")
def suggestions(request: Request, q: str = Query(..., min_length=1, max_length=200), lang: str | None = _LANG):
    """Public projects only: the browser asks from its address bar, where
    nobody expects the titles of private documentation."""
    language = _language(lang)
    base = seo.public_base_url(request)
    hits = pages_store.search(q, language=language, include_private=False)[:8]
    urls = []
    for hit in hits:
        default = content_versions.default_version(hit["project_slug"])
        urls.append(
            seo.page_url(base, _url_language(language), hit["project_slug"], default, default, hit["page_slug"])
        )
    return JSONResponse(
        [q, [h["title"] for h in hits], [h["project_name"] for h in hits], urls],
        media_type="application/x-suggestions+json",
    )


# ---- security.txt (RFC 9116) ----


@router.api_route("/.well-known/security.txt", methods=_GET, summary="Where to report a security problem")
@router.api_route("/security.txt", methods=_GET, include_in_schema=False)
def security_txt(request: Request):
    if not settings.security_contact:
        raise HTTPException(status_code=404, detail="Not found.")
    contacts = [c if "://" in c or c.startswith(("mailto:", "tel:")) else f"mailto:{c}" for c in settings.security_contact]
    # The RFC requires an end date. Half a year from now, at midnight, so the
    # file changes once a day and not with every request.
    expires = (datetime.now(timezone.utc) + timedelta(days=180)).strftime("%Y-%m-%dT00:00:00Z")
    lines = [f"Contact: {c}" for c in contacts] + [f"Expires: {expires}"]
    if site_languages.languages():
        lines.append("Preferred-Languages: " + ", ".join(site_languages.languages()))
    lines.append(f"Canonical: {seo.public_base_url(request)}/.well-known/security.txt")
    return PlainTextResponse("\n".join(lines) + "\n", headers=_CACHE)


# ---- A badge for a README ----

_BADGE_LABELS = {
    "de": {"docs": "Doku", "pages": "{n} Seiten", "page": "1 Seite", "updated": "aktualisiert"},
    "en": {"docs": "docs", "pages": "{n} pages", "page": "1 page", "updated": "updated"},
}


def _text_width(text: str) -> int:
    """Roughly, for 11px Verdana. The text is then set to exactly this length,
    so a font that is missing cannot make it run over the edge."""
    return round(sum(4 if c in "il.,:;|!'I " else 9.5 if c in "mwMW" or ord(c) > 0x2E80 else 6.8 for c in text))


def _badge(label: str, value: str, color: str) -> str:
    left, right = _text_width(label) + 12, _text_width(value) + 12
    label, value = html.escape(label), html.escape(value)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{left + right}" height="20" role="img" '
        f'aria-label="{label}: {value}"><title>{label}: {value}</title>'
        f'<clipPath id="r"><rect width="{left + right}" height="20" rx="3"/></clipPath>'
        f'<g clip-path="url(#r)"><rect width="{left}" height="20" fill="#444c56"/>'
        f'<rect x="{left}" width="{right}" height="20" fill="{color}"/></g>'
        '<g fill="#fff" font-family="Verdana,Geneva,DejaVu Sans,sans-serif" font-size="11">'
        f'<text x="6" y="14" textLength="{left - 12}">{label}</text>'
        f'<text x="{left + 6}" y="14" textLength="{right - 12}">{value}</text></g></svg>'
    )


def _dark_enough(color: str) -> str:
    """The site's accent when white text is readable on it (WCAG 4.5:1)."""
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", color or ""):
        return "#3451b2"
    channels = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    luminance = 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]
    return color if 1.05 / (luminance + 0.05) >= 4.5 else "#3451b2"


@router.api_route(
    "/p/{project_slug}/badge.svg",
    methods=_GET,
    summary="A status badge for a README",
    description="`show=pages` (default), `updated` (date of the newest change) or `version`. `label` replaces "
    "the text on the left.",
)
def badge(
    project_slug: str,
    show: str = Query(default="pages", pattern="^(pages|updated|version)$"),
    label: str = Query(default="", max_length=40),
    lang: str | None = _LANG,
):
    language = _language(lang)
    project = _public_project(project_slug, language)
    texts = _BADGE_LABELS["de" if (lang or language).startswith("de") else "en"]
    default = content_versions.default_version(project_slug)
    left = texts["docs"]
    if show == "version":
        value = snippets.variables(project_slug, default, language).get("version") or "–"
    elif show == "updated":
        newest = changelog.entries(language, project_slug, limit=1)
        left, value = f"{left} {texts['updated']}", newest[0]["date"] if newest else "–"
    else:
        count = len({row["slug"] for row in pages_store.published_variants(project["id"], default)})
        value = texts["page"] if count == 1 else texts["pages"].format(n=count)
    return Response(
        _badge(label or left, value, _dark_enough(site_branding.read_branding().get("accent") or "")),
        media_type="image/svg+xml",
        headers={"Cache-Control": "public, max-age=900", "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'"},
    )


# ---- oEmbed (https://oembed.com): a card where somebody pastes a link ----


@router.api_route(
    "/oembed",
    methods=_GET,
    summary="A preview card for a page's address",
    description="For programs that turn a pasted link into a card. 404 for an address that is not a public "
    "page, category or project here, 501 for `format=xml`.",
)
def oembed(
    request: Request,
    url: str = Query(max_length=2000),
    format: str = Query(default="json", max_length=10),
    maxwidth: int = Query(default=600, ge=1, le=10000),
):
    if format != "json":
        raise HTTPException(status_code=501, detail="Only JSON is supported.")
    base = seo.public_base_url(request)
    try:
        parts = urlsplit(url)
        ours = parts.netloc.lower() == urlsplit(base).netloc.lower()
    except ValueError:
        ours = False
    if not ours:
        raise HTTPException(status_code=404, detail="Not an address of this site.")
    route = seo.parse_route(unquote(parts.path))
    meta = seo.build_meta(route, base)
    # Only what has an address of its own: build_meta answers for a draft,
    # a private project or a typo with the site's own data and no canonical.
    if route.kind not in ("home", "project", "category", "page") or not meta.canonical:
        raise HTTPException(status_code=404, detail="Page not found.")
    e = html.escape
    card = (
        '<blockquote style="margin:0;padding:12px 16px;border:1px solid #d0d7de;border-radius:8px;'
        'font-family:system-ui,sans-serif">'
        f'<a href="{e(meta.canonical)}" style="font-weight:600">{e(meta.title)}</a>'
        + (f"<p style=\"margin:6px 0\">{e(meta.description)}</p>" if meta.description else "")
        + f"<small>{e(meta.site_name)}</small></blockquote>"
    )
    answer = {
        "version": "1.0",
        "type": "rich",
        "title": meta.title,
        "provider_name": meta.site_name,
        "provider_url": base + "/",
        "cache_age": 3600,
        "html": card,
        "width": min(maxwidth, 600),
        "height": 140,
    }
    return JSONResponse(answer, headers={"Access-Control-Allow-Origin": "*", **_CACHE})
