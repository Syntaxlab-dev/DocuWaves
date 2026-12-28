"""How many pixels the images of a page have, read from the first bytes of
each file.

With the size in the markup the browser keeps an image's place free while it
loads, instead of pushing the text down under the reader's eyes. No image
library for that: four numbers from four well-known headers are not worth a
dependency that also has to be kept patched.
"""
import functools
import posixpath
import re
from pathlib import Path
from typing import BinaryIO
from urllib.parse import unquote

from app.services import content_assets

_IMAGE_RE = re.compile(r"!\[[^\]]*\]\(\s*<?([^)\s>]+)>?[^)]*\)")
_ABSOLUTE_RE = re.compile(r"^([a-z][a-z0-9+.-]*:|//|/|#)", re.IGNORECASE)
_SVG_TAG_RE = re.compile(rb"<svg\b[^>]*>", re.IGNORECASE)
# JPEG segments that carry the size: every "start of frame", without the
# three codes in that range that mean something else.
_JPEG_FRAMES = set(range(0xC0, 0xD0)) - {0xC4, 0xC8, 0xCC}


def _jpeg(file: BinaryIO) -> tuple[int, int] | None:
    file.seek(2)
    while True:
        byte = file.read(1)
        while byte and byte != b"\xff":
            byte = file.read(1)
        while byte == b"\xff":
            byte = file.read(1)
        if not byte:
            return None
        length = int.from_bytes(file.read(2), "big")
        if length < 2:
            return None
        if byte[0] in _JPEG_FRAMES:
            data = file.read(5)
            return int.from_bytes(data[3:5], "big"), int.from_bytes(data[1:3], "big")
        file.seek(length - 2, 1)


def _webp(head: bytes) -> tuple[int, int] | None:
    kind = head[12:16]
    if kind == b"VP8X":
        return int.from_bytes(head[24:27], "little") + 1, int.from_bytes(head[27:30], "little") + 1
    if kind == b"VP8L":
        bits = int.from_bytes(head[21:25], "little")
        return (bits & 0x3FFF) + 1, (bits >> 14 & 0x3FFF) + 1
    if kind == b"VP8 ":
        return int.from_bytes(head[26:28], "little") & 0x3FFF, int.from_bytes(head[28:30], "little") & 0x3FFF
    return None


def _svg(head: bytes) -> tuple[int, int] | None:
    """Only with a width and a height in pixels: one that says "100%" or
    nothing is as large as its surroundings, and has to stay that."""
    tag = _SVG_TAG_RE.search(head)
    if not tag:
        return None
    found = [re.search(rb"\s" + name + rb"=[\"']\s*([\d.]+)(?:px)?\s*[\"']", tag.group()) for name in (b"width", b"height")]
    try:
        width, height = (round(float(match.group(1))) for match in found if match)
    except ValueError:
        return None
    return width, height


@functools.lru_cache(maxsize=2048)
def _read(path: str, _modified: int, _bytes: int) -> tuple[int, int] | None:
    try:
        with open(path, "rb") as file:
            head = file.read(4096)
            if head.startswith(b"\x89PNG\r\n\x1a\n"):
                size = int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")
            elif head.startswith((b"GIF87a", b"GIF89a")):
                size = int.from_bytes(head[6:8], "little"), int.from_bytes(head[8:10], "little")
            elif head.startswith(b"RIFF") and head[8:12] == b"WEBP":
                size = _webp(head)
            elif head.startswith(b"\xff\xd8"):
                size = _jpeg(file)
            else:
                size = _svg(head) if path.lower().endswith(".svg") else None
    except OSError:
        return None
    return size if size and size[0] > 0 and size[1] > 0 else None


def size_of(path: Path) -> tuple[int, int] | None:
    try:
        stat = path.stat()
    except OSError:
        return None
    return _read(str(path), stat.st_mtime_ns, stat.st_size)


def for_page(markdown: str, project_slug: str, version: str, category_slug: str) -> dict[str, tuple[int, int]]:
    """Sizes by the image path exactly as the page writes it, which is what
    the renderer has in hand. Images elsewhere on the web are left out:
    looking them up would mean fetching them."""
    sizes: dict[str, tuple[int, int]] = {}
    for source in set(_IMAGE_RE.findall(markdown)):
        if _ABSOLUTE_RE.match(source):
            continue
        relative = unquote(re.split(r"[?#]", source, maxsplit=1)[0])
        inside = posixpath.normpath(posixpath.join(version, category_slug, relative))
        if inside.startswith(".."):
            continue
        path = content_assets.resolve_asset(project_slug, inside, content_assets.IMAGE_TYPES)
        size = size_of(path) if path else None
        if size:
            sizes[source] = size
    return sizes
