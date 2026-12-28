"""Two small layers around every answer: revalidation and security headers.

Plain ASGI rather than BaseHTTPMiddleware, like metrics.RequestCounter.
"""
import hashlib

from starlette.datastructures import Headers, MutableHeaders

# An answer longer than this is passed on as it is rather than held in memory
# to fingerprint it (an export, a video).
_MAX_BUFFER = 4 * 1024 * 1024

_TEXT_TYPES = ("application/json", "application/feed+json", "application/xml", "application/rss+xml", "text/", "image/svg+xml")


def _matches(header: str, etag: str) -> bool:
    """If-None-Match against one tag, by weak comparison (RFC 9110, 8.8.3.2)."""
    if header.strip() == "*":
        return True
    bare = etag.removeprefix("W/")
    return any(candidate.strip().removeprefix("W/") == bare for candidate in header.split(","))


class Revalidation:
    """`ETag` on what readers fetch, and `304 Not Modified` when they have it.

    A documentation page changes rarely and is opened often: with a tag, the
    second visit costs a header instead of the page. The answer is still built
    every time -- what is saved is the transfer, and nothing can be served
    stale, because nothing is kept here.

    Left alone: anything but a 200 to a GET, the admin and sign-in APIs, an
    answer marked no-store (a signed-in reader's), and bodies too large to
    hold. An answer that brings its own tag (a file) keeps it."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] != "GET" or not _revalidates(scope["path"]):
            await self.app(scope, receive, send)
            return
        wanted = Headers(scope=scope).get("if-none-match", "")
        start: dict | None = None
        chunks: list[bytes] = []
        size = 0
        passing = False  # headers are out, everything else goes straight through
        dropping = False  # answered with 304, the body goes nowhere

        async def sending(message):
            nonlocal start, size, passing, dropping
            if dropping:
                return
            if passing:
                await send(message)
                return
            if message["type"] == "http.response.start":
                headers = MutableHeaders(raw=message.setdefault("headers", []))
                own = headers.get("etag")
                cacheable = message["status"] == 200 and "no-store" not in headers.get("cache-control", "")
                if cacheable and own:
                    if wanted and _matches(wanted, own):
                        dropping = True
                        await _not_modified(send, headers)
                        return
                elif cacheable and headers.get("content-type", "").startswith(_TEXT_TYPES):
                    start = message
                    return
                passing = True
                await send(message)
                return
            if message["type"] != "http.response.body" or start is None:
                await send(message)
                return
            chunks.append(message.get("body", b""))
            size += len(chunks[-1])
            if message.get("more_body") and size <= _MAX_BUFFER:
                return
            body = b"".join(chunks)
            if not message.get("more_body"):
                headers = MutableHeaders(raw=start["headers"])
                # Weak: the bytes on the wire differ once compressed.
                headers["ETag"] = f'W/"{hashlib.sha256(body).hexdigest()[:24]}"'
                if wanted and _matches(wanted, headers["etag"]):
                    dropping = True
                    await _not_modified(send, headers)
                    return
            passing = True
            await send(start)
            await send({"type": "http.response.body", "body": body, "more_body": bool(message.get("more_body"))})

        await self.app(scope, receive, sending)


def _revalidates(path: str) -> bool:
    if path.startswith("/api/"):
        return path.startswith("/api/public/")
    return path not in ("/health", "/ready", "/metrics")


async def _not_modified(send, headers: MutableHeaders) -> None:
    kept = [
        (name, value)
        for name, value in headers.raw
        if name.lower() not in (b"content-length", b"content-type", b"content-encoding")
    ]
    await send({"type": "http.response.start", "status": 304, "headers": kept})
    await send({"type": "http.response.body", "body": b""})


class SecurityHeaders:
    """The headers every answer should carry, unless a route set its own.

    Framing is refused for the admin area and the sign-in only: a page of the
    public documentation inside somebody's intranet is a use, not an attack,
    and nothing there can be clicked that changes anything. HSTS is missing on
    purpose: whether a host is https-only is for the proxy in front to say."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        path = scope["path"]

        async def sending(message):
            if message["type"] == "http.response.start":
                headers = MutableHeaders(raw=message.setdefault("headers", []))
                headers.setdefault("X-Content-Type-Options", "nosniff")
                headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
                if _private_area(path):
                    headers.setdefault("X-Frame-Options", "SAMEORIGIN")
                    headers.setdefault("Content-Security-Policy", "frame-ancestors 'self'")
                if path.startswith(("/api/", "/admin", "/preview/")) and not path.startswith(_ASSETS):
                    # robots.txt asks crawlers not to fetch these; this is for
                    # the one that found the address in a link instead.
                    headers.setdefault("X-Robots-Tag", "noindex")
            await send(message)

        await self.app(scope, receive, sending)


# Pictures are served from the API and belong in an image search.
_ASSETS = ("/api/public/assets/", "/api/public/site/assets/")


def _private_area(path: str) -> bool:
    return path == "/admin" or path.startswith("/admin/") or path.rstrip("/").endswith("/login")
