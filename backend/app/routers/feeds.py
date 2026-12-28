"""Feeds of the changelog: /feed.xml for the whole site,
/p/<project>/feed.xml for one project, /p/<project>/c/<category>/feed.xml
for one category and /p/<project>/pages/<page>/feed.xml for one page --
`?lang=` for a language other than the default one. Each sits next to the
public address it follows, with /feed.xml on the end.

A page's feed has one item per change rather than a history: the changelog
keeps a page's newest change, and the item's guid carries its date, so every
update arrives in the reader as a new item. That is what subscribing to a
page is for -- "tell me when this changes" -- and it needs no list of every
edit ever made.

Root paths rather than /api/public/*, for the same reason as the sitemap:
a feed URL is something people paste into a reader, and it should read like
the site it belongs to. Registered before main.py's catch-all SPA route.

RSS 2.0 rather than Atom: it is what every reader, every "subscribe" button
and every chat integration (Slack's /feed, Discord bots, Mattermost)
understands without asking. The items are the changelog's own (services/
changelog.py) -- published pages only, never an author or commit message.

Each of the four also answers at /feed.json, in the JSON Feed format
(https://jsonfeed.org/version/1.1): the same items for a script or a widget
that would rather not parse XML.
"""
from email.utils import format_datetime
from datetime import datetime
from xml.sax.saxutils import escape

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import JSONResponse, Response

from app.services import (
    categories_store,
    changelog,
    content_versions,
    pages_store,
    projects_store,
    seo,
    site_branding,
    site_languages,
)

router = APIRouter(tags=["public"])

_ITEMS = 30
_CACHE = "public, max-age=900"

_LABELS = {
    "de": {"new": "Neu", "updated": "Aktualisiert", "title": "Neu & aktualisiert"},
    "en": {"new": "New", "updated": "Updated", "title": "New & updated"},
}


def _language(lang: str | None) -> str:
    if lang and lang in site_languages.languages():
        return lang
    return site_languages.default_language()


def _labels(language: str) -> dict:
    return _LABELS["de" if (language or "").startswith("de") else "en"]


def _rfc822(timestamp: str) -> str:
    try:
        return format_datetime(datetime.fromisoformat(timestamp))
    except ValueError:
        return ""


def _feed(
    base: str, language: str, project: dict | None, category: dict | None = None, page: dict | None = None
) -> dict:
    """What both formats are written from."""
    branding = site_branding.read_branding()
    site_name = site_languages.pick(branding["name"], branding.get("name_i18n") or {}, language)
    labels = _labels(language)
    lang_prefix = language if site_languages.is_multilingual() else ""
    if project and page:
        default = content_versions.default_version(project["slug"])
        title = f"{page['title']} – {project['name']}"
        home = seo.page_url(base, lang_prefix, project["slug"], default, default, page["slug"])
    elif project and category:
        default = content_versions.default_version(project["slug"])
        title = f"{category['name']} – {project['name']} – {labels['title']}"
        home = seo.section_url(base, lang_prefix, project["slug"], default, default, category["slug"])
    elif project:
        default = content_versions.default_version(project["slug"])
        title = f"{project['name']} – {labels['title']}"
        home = seo.section_url(base, lang_prefix, project["slug"], default, default)
    else:
        title = f"{site_name} – {labels['title']}"
        home = seo.home_url(base, lang_prefix)

    items = []
    selected = changelog.entries(
        language,
        project["slug"] if project else "",
        limit=_ITEMS,
        category_slug=category["slug"] if category else "",
        page_slug=page["slug"] if page else "",
    )
    for entry in selected:
        default = content_versions.default_version(entry["project_slug"])
        link = seo.page_url(base, lang_prefix, entry["project_slug"], default, default, entry["page_slug"])
        items.append({
            "title": f"{labels[entry['kind']]}: {entry['title']}",
            "link": link,
            # The guid changes with the date, so an update is a NEW item to a
            # feed reader -- the same guid would be taken as "already read".
            "guid": f"{link}#{entry['kind']}-{entry['date']}",
            "timestamp": entry["timestamp"],
            "category": f"{entry['project_name']} / {entry['category_name']}",
            "summary": entry["summary"],
        })
    return {"title": title, "home": home, "language": language, "items": items}


def feed_xml(
    base: str, language: str, project: dict | None, category: dict | None = None, page: dict | None = None
) -> str:
    feed = _feed(base, language, project, category, page)
    items = [
        "    <item>\n"
        f"      <title>{escape(item['title'])}</title>\n"
        f"      <link>{escape(item['link'])}</link>\n"
        f'      <guid isPermaLink="false">{escape(item["guid"])}</guid>\n'
        f"      <pubDate>{_rfc822(item['timestamp'])}</pubDate>\n"
        f"      <category>{escape(item['category'])}</category>\n"
        f"      <description>{escape(item['summary'])}</description>\n"
        "    </item>\n"
        for item in feed["items"]
    ]
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rss version="2.0">\n'
        "  <channel>\n"
        f"    <title>{escape(feed['title'])}</title>\n"
        f"    <link>{escape(feed['home'])}</link>\n"
        f"    <description>{escape(feed['title'])}</description>\n"
        + (f"    <language>{escape(language)}</language>\n" if language else "")
        + "".join(items)
        + "  </channel>\n</rss>\n"
    )


def _json_feed(feed: dict, feed_url: str) -> Response:
    document = {
        "version": "https://jsonfeed.org/version/1.1",
        "title": feed["title"],
        "home_page_url": feed["home"],
        "feed_url": feed_url,
        **({"language": feed["language"]} if feed["language"] else {}),
        "items": [
            {
                "id": item["guid"],
                "url": item["link"],
                "title": item["title"],
                "content_text": item["summary"],
                "date_published": item["timestamp"],
                "tags": [item["category"]],
            }
            for item in feed["items"]
        ],
    }
    return JSONResponse(
        document,
        media_type="application/feed+json",
        # Readable from a script on another site, like the search widget.
        headers={"Cache-Control": _CACHE, "Access-Control-Allow-Origin": "*"},
    )


def _answer(
    request: Request, language: str, project: dict | None, category: dict | None = None, page: dict | None = None
) -> Response:
    base = seo.public_base_url(request)
    if request.url.path.endswith(".json"):
        query = f"?{request.url.query}" if request.url.query else ""
        return _json_feed(_feed(base, language, project, category, page), base + request.url.path + query)
    return _response(feed_xml(base, language, project, category, page))


def _response(body: str) -> Response:
    return Response(body, media_type="application/rss+xml; charset=utf-8", headers={"Cache-Control": _CACHE})


@router.api_route("/feed.json", methods=["GET", "HEAD"], include_in_schema=False)
@router.api_route("/feed.xml", methods=["GET", "HEAD"], summary="RSS feed: new and updated pages, whole site")
def site_feed(request: Request, lang: str | None = Query(default=None, max_length=20)):
    return _answer(request, _language(lang), None)


@router.api_route("/p/{project_slug}/feed.json", methods=["GET", "HEAD"], include_in_schema=False)
@router.api_route(
    "/p/{project_slug}/feed.xml", methods=["GET", "HEAD"], summary="RSS feed: new and updated pages, one project"
)
def project_feed(project_slug: str, request: Request, lang: str | None = Query(default=None, max_length=20)):
    language = _language(lang)
    project = _public_project(project_slug, language)
    return _answer(request, language, project)


def _public_project(project_slug: str, language: str) -> dict:
    project = projects_store.get_project_by_slug(project_slug, language)
    # A private project has no feed: feed readers never sign in, and what is
    # in a feed reader stays there (services/visibility.py).
    if project is None or project.get("private"):
        raise HTTPException(status_code=404, detail="Project not found.")
    return project


@router.api_route("/p/{project_slug}/c/{category_slug}/feed.json", methods=["GET", "HEAD"], include_in_schema=False)
@router.api_route(
    "/p/{project_slug}/c/{category_slug}/feed.xml",
    methods=["GET", "HEAD"],
    summary="RSS feed: new and updated pages, one category",
)
def category_feed(
    project_slug: str, category_slug: str, request: Request, lang: str | None = Query(default=None, max_length=20)
):
    language = _language(lang)
    project = _public_project(project_slug, language)
    default = content_versions.default_version(project_slug)
    category = categories_store.get_category_by_slug(project["id"], category_slug, language, default)
    # Only a category a reader can see: one with a published page in it.
    if category is None or not pages_store.list_pages(category["id"], published_only=True):
        raise HTTPException(status_code=404, detail="Category not found.")
    return _answer(request, language, project, category=category)


@router.api_route("/p/{project_slug}/pages/{page_slug}/feed.json", methods=["GET", "HEAD"], include_in_schema=False)
@router.api_route(
    "/p/{project_slug}/pages/{page_slug}/feed.xml",
    methods=["GET", "HEAD"],
    summary="RSS feed: when one page is published or changed",
)
def page_feed(project_slug: str, page_slug: str, request: Request, lang: str | None = Query(default=None, max_length=20)):
    language = _language(lang)
    project = _public_project(project_slug, language)
    default = content_versions.default_version(project_slug)
    page = pages_store.resolve_page(project["id"], page_slug, language, published_only=True, version=default)
    # A draft has no feed: from out here it does not exist.
    if page is None:
        raise HTTPException(status_code=404, detail="Page not found.")
    return _answer(request, language, project, page=page)
