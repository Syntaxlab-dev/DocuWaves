import asyncio
import logging
import re
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.gzip import GZipMiddleware
from starlette.middleware.sessions import SessionMiddleware

from app.auth_guard import AuthGuardMiddleware
from app.routers import admin_content, api_tokens, auth, discovery, feeds, mcp, mfa, operations, public_content, rest_api, sitemap, sync, users
from app.services import content_sync, content_versions, db, git_content_repo, maintenance, metrics, page_expiry, quality, readiness, site_branding, scheduled_publish, seo, session_registry_store, session_secret, site_redirects, team_mail
from app import http_responses, version
from app.settings import settings

log = logging.getLogger("docuwaves")


async def _periodic_content_sync() -> None:
    """Background loop: pulls the content repo and reindexes on a timer, so
    a merged community pull request shows up without anyone having to press
    'Sync now' -- see CONTENT_REPO_SYNC_INTERVAL_SECONDS. Runs forever until
    the app shuts down (see lifespan's task.cancel() below); a single failed
    sync (network blip, transient conflict) just gets logged and retried
    next interval, never crashes the app."""
    while True:
        await asyncio.sleep(settings.content_repo_sync_interval_seconds)
        try:
            if maintenance.is_on():
                continue
            git_content_repo.sync_pull()
            content_sync.full_sync()
        except git_content_repo.GitContentError as exc:
            log.warning("Periodic content repo sync failed: %s", exc)


async def _scheduled_publishing() -> None:
    """Background loop: once a minute, publishes the drafts whose scheduled
    time has come (services/scheduled_publish.py). Runs on every instance,
    remote or not -- unlike the sync loop, its work originates here."""
    while True:
        await asyncio.sleep(scheduled_publish.TICK_SECONDS)
        try:
            # What comes due meanwhile is published when maintenance ends.
            if await asyncio.to_thread(maintenance.is_on):
                continue
            await asyncio.to_thread(scheduled_publish.run_due)
            await asyncio.to_thread(page_expiry.run_due)
        except Exception:  # noqa: BLE001 -- logged; the next tick tries again
            log.exception("Scheduled publishing failed")


async def _team_mail() -> None:
    """Background loop: reminders and the weekly message (services/team_mail.py),
    which itself knows whether today's have gone out."""
    while True:
        await asyncio.sleep(10 * 60)
        try:
            await asyncio.to_thread(team_mail.run_due)
        except Exception:  # noqa: BLE001 -- logged; the next round tries again
            log.exception("Sending reminders failed")


async def _daily_quality() -> None:
    """Background loop: today's quality score of every project, so its curve
    has no gaps on the days nobody opens the report."""
    # Not during startup, and several times a day: a container that restarts
    # often would otherwise never get to it.
    while True:
        await asyncio.sleep(6 * 60 * 60)
        try:
            await asyncio.to_thread(quality.record_all)
        except Exception:  # noqa: BLE001 -- logged; the next round tries again
            log.exception("Recording the quality scores failed")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    log.info("DocuWaves %s starting", version.describe())
    db.init_schema()
    session_registry_store.prune_stale()
    sync_task: asyncio.Task | None = None
    try:
        # Unconditional, because there is always a content repository: with
        # no CONTENT_REPO_URL set this initialises a local one in the data
        # volume, which is a complete content repo -- commits, history,
        # diffs, restore -- minus a remote. See services/git_content_repo.py.
        git_content_repo.ensure_clone()
        # Pull before indexing. ensure_clone() only clones when the working
        # copy is missing; on every restart after the first it reuses what's
        # already on disk, so without this the index was rebuilt from a
        # checkout that could be days old and commits pushed while the
        # container was down stayed invisible until the first periodic sync
        # or a manual "Sync now". Returns immediately with no remote
        # configured -- there is no second copy of the content to pull from.
        git_content_repo.sync_pull()
    except git_content_repo.GitContentError as exc:
        # Doesn't prevent startup -- the admin UI's content-repo status panel
        # surfaces this instead of the app refusing to boot over what might
        # just be a transient network issue.
        log.warning("Initial content repo sync failed: %s", exc)
    # Reindex from the working copy on disk whether or not the pull above got
    # through: it lives on the same persistent volume as the index, so its
    # files are there either way -- and after db.init_schema() has rebuilt the
    # content tables for a new schema (see db.py) this is the call that fills
    # them again, which must not hinge on the network being up at that moment.
    # full_sync() itself no-ops when there is no checkout at all, so a failed
    # FIRST clone still can't empty anything.
    try:
        content_sync.full_sync()
    except Exception:
        # Deliberately broad, and deliberately not fatal. Whatever the
        # index makes of the files, one committed file must never be able
        # to stop the application from starting -- a duplicate page slug
        # used to raise straight out of here and the container exited,
        # taking the public site down with no way in to see why. Coming
        # up with a stale or partial index and a logged reason leaves the
        # admin area reachable, which is where the operator fixes it.
        log.exception("Initial content index failed; starting with whatever the index already holds")
    if git_content_repo.has_remote():
        # Only with a remote. The loop exists to pick up commits made
        # somewhere ELSE (a merged pull request, another clone) -- on a
        # local-only instance this process is the sole writer and every write
        # reindexes itself, so there is nothing for it to find.
        sync_task = asyncio.create_task(_periodic_content_sync())
    background = [asyncio.create_task(_scheduled_publishing()), asyncio.create_task(_daily_quality())]
    background.append(asyncio.create_task(_team_mail()))
    yield
    for task in background:
        task.cancel()
    if sync_task is not None:
        sync_task.cancel()


app = FastAPI(
    title="DocuWaves API",
    description="Self-hosted documentation CMS: multiple projects, each with categories and Markdown pages. "
    "Content lives as Markdown+YAML files in a Git repo -- a local one inside the data volume by default, "
    "needing no account or token, or a remote you connect so a community can contribute via pull request. "
    "Edited through a browser UI that commits (and pushes, when there is a remote) on save. The database "
    "(SQLite by default, optional PostgreSQL) is just a rebuildable search/browse index over those files. "
    "Interactive docs at /docs.",
    lifespan=lifespan,
)

# Middleware order: Starlette wraps the LAST-added middleware as the
# OUTERMOST layer. SessionMiddleware must run before AuthGuardMiddleware so
# request.session is populated by the time the guard reads it -- so
# AuthGuardMiddleware is added first (innermost), SessionMiddleware second.
app.add_middleware(AuthGuardMiddleware)
app.add_middleware(
    SessionMiddleware,
    secret_key=session_secret.get_or_create_secret(),
    max_age=30 * 24 * 3600,
    same_site="lax",
    # Off by default because an instance may well be reached over plain HTTP
    # on a LAN; see SESSION_COOKIE_SECURE in settings.py for when it is on.
    https_only=settings.session_cookie_secure,
)
# In this order around the app: the ETag is taken from the text itself, then
# it is compressed (app/http_responses.py).
app.add_middleware(http_responses.Revalidation)
app.add_middleware(http_responses.SecurityHeaders)
app.add_middleware(GZipMiddleware, minimum_size=1000, compresslevel=6)
# Outermost, so it times and counts every answer, refusals included.
app.add_middleware(metrics.RequestCounter)


@app.exception_handler(content_versions.FrozenVersionError)
def _frozen_version_handler(_request: Request, exc: content_versions.FrozenVersionError) -> JSONResponse:
    """A write aimed at a frozen documentation version, refused. Registered
    centrally rather than caught in each admin route so that EVERY write
    path is covered by construction -- including one added later that
    forgets to wrap its store call -- and so the reason the store raised
    (which names the version and the file to edit instead) is what the
    caller actually reads. 403 rather than 409: nothing conflicted, this
    version is simply read-only. `detail` matches the shape every other
    error in this API uses, so the frontend's own error handling shows it
    without a special case."""
    return JSONResponse(status_code=403, content={"detail": str(exc)})


app.include_router(auth.router)
app.include_router(mfa.router)
app.include_router(admin_content.router)
app.include_router(api_tokens.router)
app.include_router(users.router)
# Before the catch-all SPA route below, like every other router -- and after
# the admin ones, so /api/admin/tokens is matched by its own router rather
# than by anything more general.
app.include_router(operations.router)
app.include_router(mcp.router)
app.include_router(rest_api.router)
app.include_router(sync.router)
app.include_router(public_content.router)
# /sitemap.xml and /robots.txt: root paths, so they have to be registered
# before the catch-all SPA route below (which would otherwise 404 the first
# as a scanner path and hand the second the app shell).
app.include_router(sitemap.router)
# /feed.xml and /p/<project>/feed.xml: root paths too, see routers/feeds.py.
app.include_router(feeds.router)
# /llms.txt, pages as Markdown, badges, oEmbed, OpenSearch, security.txt.
app.include_router(discovery.router)


@app.api_route("/health", methods=["GET", "HEAD"], summary="Health check", description="Confirms the database is reachable -- used by Docker's own HEALTHCHECK.")
def health():
    with db.get_connection() as conn:
        conn.execute("SELECT 1")
    return {"ok": True, "version": version.VERSION}


@app.api_route("/ready", methods=["GET", "HEAD"], summary="Readiness check")
def ready():
    """For a load balancer or Kubernetes: 200 once the database, the content
    and the index are there, 503 with the missing part otherwise
    (services/readiness.py). Docker's HEALTHCHECK asks /health."""
    parts = readiness.check()
    return JSONResponse(
        {"ready": all(parts.values()), **parts},
        status_code=200 if all(parts.values()) else 503,
        headers={"Cache-Control": "no-store"},
    )


_MEDIA_TYPES = {".svg": "image/svg+xml", ".png": "image/png", ".webp": "image/webp", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}


@app.get("/manifest.webmanifest", include_in_schema=False)
def web_manifest():
    """What makes the site installable as an app: its name and colour from
    the branding (content/_site.yml), the built-in icons, and the site's own
    favicon first when one is set. Offline reading is the service worker's
    part (frontend public/sw.js)."""
    branding = site_branding.read_branding()
    name = branding["name"]
    icons = [
        {"src": "/icon-192.png", "sizes": "192x192", "type": "image/png"},
        {"src": "/icon-512.png", "sizes": "512x512", "type": "image/png"},
        {"src": "/favicon.svg", "sizes": "any", "type": "image/svg+xml"},
    ]
    favicon = branding.get("favicon_url") or ""
    kind = _MEDIA_TYPES.get(Path(favicon.split("?", 1)[0]).suffix.lower())
    if favicon and kind:
        icons.insert(0, {"src": favicon, "sizes": "any" if kind == "image/svg+xml" else "512x512", "type": kind})
    manifest = {
        "name": name,
        "short_name": name[:12] if len(name) > 12 else name,
        "description": branding.get("tagline") or "",
        "start_url": "/",
        "scope": "/",
        "display": "standalone",
        "background_color": "#ffffff",
        "theme_color": branding.get("accent") or "#0b63ce",
        "icons": icons,
    }
    return JSONResponse(manifest, media_type="application/manifest+json", headers={"Cache-Control": "no-cache"})


@app.get("/metrics", include_in_schema=False)
def prometheus_metrics(request: Request):
    """Prometheus metrics, for a scraper holding METRICS_TOKEN (services/metrics.py).
    Without it -- or with metrics off -- the same 404 as any unknown path."""
    if not metrics.allowed(request.headers.get("authorization", "")):
        raise HTTPException(status_code=404, detail="Not Found")
    return PlainTextResponse(metrics.render(), media_type="text/plain; version=0.0.4; charset=utf-8")

# Resolved (not just absolute): serve_spa below compares it against a resolved
# candidate path, so a symlinked bundle directory would otherwise never match.
FRONTEND_DIST = (Path(__file__).resolve().parent.parent / "static").resolve()

class _ImmutableStatic(StaticFiles):
    """The bundle's filenames contain a content hash (index-DEpV2D4Z.js), so a
    changed file is a changed URL and an old one can be kept forever."""

    def file_response(self, *args, **kwargs):
        response = super().file_response(*args, **kwargs)
        response.headers["Cache-Control"] = _IMMUTABLE_CACHE
        return response


_IMMUTABLE_CACHE = "public, max-age=31536000, immutable"

# A named set of extensions rather than "anything that looks like a file":
# a documentation version is part of the URL and its id routinely contains a
# dot (/p/cachepanel/v2.0), so a general rule would 404 a real page. These
# are extensions a client-side route never ends in -- server languages and
# config files nobody here serves (what the scanners ask for), plus the
# static types a browser requests on its own and should be told plainly do
# not exist instead of being handed HTML.
_SCANNABLE_FILE = re.compile(
    r"\.(php\d?|asp|aspx|jsp|cgi|pl|sh|bash|exe|dll|env|sql|bak|old|swp|ini|conf|cfg|log|"
    r"git|zip|tar|gz|rar|7z|xml|png|jpe?g|gif|ico|svg|webp|avif|woff2?|ttf|map)$",
    re.IGNORECASE,
)

if FRONTEND_DIST.exists():
    app.mount("/assets", _ImmutableStatic(directory=FRONTEND_DIST / "assets"), name="assets")

    @app.api_route("/{full_path:path}", methods=["GET", "HEAD"])
    def serve_spa(full_path: str, request: Request):
        # full_path is whatever the client asked for, so it has to be contained
        # to the bundle directory before it is ever handed to FileResponse.
        # Without this, `GET /../../data/content-repo/.git/config` walked
        # straight out of the bundle and returned the content repo's push
        # token (git_content_repo embeds it in the clone's origin URL), the
        # SQLite index with the admin password hash, and the session secret --
        # unauthenticated. Resolve both sides and compare the resolved paths;
        # a prefix check on the unresolved path would still be fooled by a
        # symlink inside the bundle pointing outward.
        # An /api/ path that reached this catch-all matched no router, so it
        # is a wrong URL, not a client-side route. Returning the SPA shell
        # with a 200 hands an API caller HTML where it expects JSON, and the
        # status code says it worked -- a typo'd endpoint then looks like an
        # empty success rather than a mistake.
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not found.")

        candidate = (FRONTEND_DIST / full_path).resolve()
        index = FRONTEND_DIST / "index.html"
        if full_path and candidate.is_relative_to(FRONTEND_DIST) and candidate.is_file():
            return FileResponse(candidate)

        # The operator's own redirects, for addresses of whatever the docs
        # lived in before. Ahead of the file check below: those addresses
        # often end in .html or .php.
        elsewhere = site_redirects.lookup(full_path)
        if elsewhere is not None:
            query = request.url.query
            if query and "?" not in elsewhere and "#" not in elsewhere:
                elsewhere += f"?{query}"
            return RedirectResponse(elsewhere, status_code=301)

        # A reader's URL is a client-side route and has no file extension
        # (/p/cachepanel/pages/installation). A request for a FILE that the
        # bundle does not contain is either a browser asking for something
        # optional (favicon.png) or a scanner walking a list -- wp-login.php,
        # wlwmanifest.xml, and twenty variations. Answering those with the SPA
        # shell and a 200 tells the scanner it found something, so it keeps
        # going, and hands a browser HTML where it asked for an image.
        if _SCANNABLE_FILE.search(full_path):
            raise HTTPException(status_code=404, detail="Not found.")

        # Anything else is a client-side route (or an escape attempt): hand back
        # the SPA shell and let the router decide, exactly as before.
        #
        # ...with this URL's own <title>, description, Open Graph tags,
        # canonical and JSON-LD spliced into its <head> first, when it is a
        # public reading URL (see services/seo.py). Everything a crawler --
        # a search engine's first pass, or a chat client building a link
        # preview -- knows about a page has to be in this response, because
        # neither of them runs the JavaScript that would fill the shell in.
        # None means "nothing to add here": the admin area, which gets no
        # metadata and pays for no lookup, or anything at all that went
        # wrong; either way the plain shell below is served exactly as it
        # was before, and the app is identical in the browser regardless.
        #
        # no-cache (revalidate, not "never store"): index.html names the
        # content-hashed bundle, so a stale copy of THIS file pins a browser
        # to the previous release -- an operator who deploys an update keeps
        # seeing the old UI and reasonably concludes the deploy did nothing.
        # The header is spelled out on both branches rather than set once
        # afterwards, so neither can lose it.
        # FileResponse answers a revalidation with the whole file rather than
        # a 304 (only StaticFiles handles If-None-Match) -- fine at a few KB,
        # and the big hashed bundle it points at is cached forever anyway.
        # A renamed page's old address: a permanent redirect to the new one,
        # with the query (?lang=...) kept.
        moved = seo.page_redirect(full_path)
        if moved is not None:
            query = request.url.query
            return RedirectResponse(moved + (f"?{query}" if query else ""), status_code=301)
        document = seo.render_index(index, full_path, request)
        if document is not None:
            return HTMLResponse(document, headers={"Cache-Control": "no-cache"})
        return FileResponse(index, headers={"Cache-Control": "no-cache"})
