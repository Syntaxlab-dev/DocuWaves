"""Redirects from any address on this site: `content/_redirects.yml`.

services/page_redirects.py looks after pages that were renamed HERE. This is
for everything that came before: a site that moved to DocuWaves has links all
over the web to `/docs/install.html` or `/wiki/Setup`, and they should arrive.

    # content/_redirects.yml
    paths:
      /docs/install.html: /p/guide/pages/installation
      /wiki/*: /p/wiki/pages/*
      /shop: https://shop.example.com/

A source ending in `/*` matches everything below it, and a `*` at the end of
the target is replaced by what it matched. An exact entry wins over a
wildcard, a longer wildcard over a shorter one.

In the content repo like the rest of the documentation, and with the same
rule as a page redirect: it is only followed when nothing answers at that
address (seo.is_unclaimed), so an entry can never hide a page.
"""
import logging
import re
from pathlib import Path
from urllib.parse import quote, unquote

import yaml

from app.services import content_files
from app.settings import settings

log = logging.getLogger("docuwaves")

_FILENAME = "_redirects.yml"
_HEADER = "# Old addresses and where they lead now (services/site_redirects.py).\n"
MAX_REDIRECTS = 5000
_MAX_HOPS = 5
# No whitespace, quotes or angle brackets; not `//host`, which a browser
# reads as another site.
_TARGET = re.compile(r"^(?:https?://[^\s\"'<>\\]+|/(?!/)[^\s\"'<>\\]*)$")

_cache: tuple[tuple, dict[str, str]] | None = None


def _path() -> Path:
    return content_files.content_root() / _FILENAME


def _source(raw) -> str:
    """An old address in the one form lookups use: a leading slash, no
    trailing one, percent-escapes resolved. "" for anything unusable."""
    text = unquote(str(raw).strip()).split("?")[0].split("#")[0]
    if not text or "://" in text:
        return ""
    return "/" + text.strip("/")


def read() -> dict[str, str]:
    global _cache
    path = _path()
    try:
        stat = path.stat()
    except OSError:
        return {}
    key = (str(path), stat.st_mtime_ns, stat.st_size)
    if _cache is not None and _cache[0] == key:
        return _cache[1]
    entries: dict[str, str] = {}
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError, yaml.YAMLError):
        log.warning("Could not read %s; no redirects", path)
        data = None
    raw = data.get("paths") if isinstance(data, dict) else None
    for old, new in (raw.items() if isinstance(raw, dict) else ()):
        source, target = _source(old if old is not None else ""), str(new or "").strip()
        if source and source != "/" and _TARGET.match(target):
            entries[source] = target
        else:
            log.warning("%s: ignoring the redirect %r", _FILENAME, old)
    _cache = (key, entries)
    return entries


def write(entries: list[tuple[str, str]]) -> str:
    """Replaces the file. ValueError names the first entry that is wrong."""
    cleaned: dict[str, str] = {}
    for old, new in entries:
        source, target = _source(old), new.strip()
        if not source or source == "/" or "*" in source.removesuffix("/*"):
            raise ValueError(f"'{old}' is not an address on this site. It looks like /old/page or /old/*.")
        if not _TARGET.match(target):
            raise ValueError(f"'{new}' is not a target. It starts with / or https://.")
        cleaned[source] = target
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    body = yaml.safe_dump({"paths": dict(sorted(cleaned.items()))}, allow_unicode=True, sort_keys=False)
    path.write_text(_HEADER + body, encoding="utf-8")
    return str(path.relative_to(Path(settings.content_repo_path)))


def _match(entries: dict[str, str], address: str) -> str | None:
    if address in entries:
        return entries[address]
    best = ""
    for source in entries:
        if source.endswith("/*") and address.startswith(source[:-1]) and len(source) > len(best):
            best = source
    if not best:
        return None
    target, rest = entries[best], address[len(best) - 1:]
    # Quoted: the rest comes from the visitor's URL and goes into a header.
    return target[:-1] + quote(rest) if target.endswith("*") else target


def lookup(full_path: str) -> str | None:
    """Where to send a request for this address, or None. Chains are followed
    here, so a visitor is sent once, and a loop is no redirect at all."""
    try:
        entries = read()
        if not entries:
            return None
        address = _source(full_path)
        target = _match(entries, address) if address else None
        if target is None:
            return None
        from app.services import seo

        if not seo.is_unclaimed(full_path):
            return None
        seen = {address}
        for _ in range(_MAX_HOPS):
            if not target.startswith("/"):
                return target
            here = _source(target)
            if here in seen:
                return None
            seen.add(here)
            further = _match(entries, here)
            if further is None or not seo.is_unclaimed(here):
                return target
            target = further
        return None
    except Exception:
        # A wrong redirect file must not take the site down.
        log.exception("Could not look up a redirect for %r", full_path)
        return None
