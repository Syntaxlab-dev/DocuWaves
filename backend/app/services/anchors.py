"""The addresses inside a page: what `#...` can point at.

The rule here has to match frontend/src/lib/headings.ts (and lib/tabs.ts and
lib/blockGroups.ts) exactly: the ids are the ones those files emit, and a
second slugifier that disagreed would report working links as broken and send
search hits nowhere. It is duplicated here rather than shared because one is
TypeScript in the browser and one is Python on the server -- the honest
options were duplication with this note on it, or a build step to generate
one from the other.
"""
import re

_FENCE_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
_ATX_HEADING_RE = re.compile(r"^ {0,3}(#{1,6})[ \t]+(.*?)(?:[ \t]+#+)?[ \t]*$")
# Groups whose headings are buttons rather than sections.
_GROUP_RE = re.compile(r"^<!--\s*(/?)(details|faq|tabs)\s*-->$", re.IGNORECASE)
_INLINE_LINK_RE = re.compile(r"!?\[([^\]]*)\]\([^)]*\)")
_INLINE_NOISE_RE = re.compile(r"[`*~]")
_NON_SLUG_RE = re.compile(r"[^\w\s-]", re.UNICODE)
_SPACE_RUN_RE = re.compile(r"[\s-]+")


def inline_text(markdown: str) -> str:
    return _INLINE_NOISE_RE.sub("", _INLINE_LINK_RE.sub(r"\1", markdown)).strip()


def slugify_heading(text: str) -> str:
    # \w in Python's re with re.UNICODE covers letters, digits AND underscore,
    # where the TypeScript side uses \p{L}\p{N} -- so underscores are stripped
    # explicitly to keep the two identical.
    cleaned = _NON_SLUG_RE.sub("", text.lower()).replace("_", "")
    return _SPACE_RUN_RE.sub("-", cleaned.strip()) or "section"


def _group_end(lines: list[tuple[str, bool]], start: int, name: str) -> int | None:
    """The line closing the group opened just before `start`, past groups of
    the same kind inside it; None when it is never closed (it then renders
    as ordinary headings)."""
    depth = 1
    for index in range(start, len(lines)):
        text, is_code = lines[index]
        if is_code:
            continue
        marker = _GROUP_RE.match(text.strip())
        if marker and marker.group(2).lower() == name:
            depth += -1 if marker.group(1) else 1
            if depth == 0:
                return index
    return None


def anchors(markdown: str) -> list[tuple[int, str, str]]:
    """(line, id, title) of everything on a page that has an address, in the
    order of the page, with the de-duplication suffixes the renderer applies:
    headings down to h4, `q-...` for text that folds and `tab-...` for tabs."""
    lines: list[tuple[str, bool]] = []  # (line, is it code)
    fence: str | None = None
    for line in markdown.split("\n"):
        match = _FENCE_RE.match(line)
        if fence is not None:
            if match and match.group(1)[0] == fence[0] and len(match.group(1)) >= len(fence):
                fence = None
            lines.append((line, True))
            continue
        if match:
            fence = match.group(1)
        lines.append((line, match is not None))

    found: list[tuple[int, str, str]] = []
    headings: list[tuple[int, int, str]] = []

    def scan(start: int, end: int, group: str) -> None:
        # In a group the first heading's level names its parts, and no other
        # heading in there gets an address.
        part_level = 0
        index = start
        while index < end:
            number, (text, is_code) = index, lines[index]
            index += 1
            if is_code:
                continue
            marker = _GROUP_RE.match(text.strip())
            if marker and not marker.group(1):
                name = marker.group(2).lower()
                closing = _group_end(lines, index, name)
                if closing is not None and closing < end:
                    scan(index, closing, name)
                    index = closing + 1
                continue
            heading = _ATX_HEADING_RE.match(text)
            title = inline_text(heading.group(2)) if heading else ""
            if not heading or not title:
                continue
            level = len(heading.group(1))
            if not group:
                if 2 <= level <= 4:
                    headings.append((level, number, title))
                continue
            part_level = part_level or level
            if level == part_level:
                found.append((number, f"{'tab' if group == 'tabs' else 'q'}-{slugify_heading(title)}", title))

    scan(0, len(lines), "")

    # h2 and h3 first, as in headings.ts: an h4 never takes their address.
    used: set[str] = set()
    for _, number, title in sorted(headings, key=lambda h: h[0] == 4):
        base = slugify_heading(title)
        candidate, n = base, 2
        while candidate in used:
            candidate, n = f"{base}-{n}", n + 1
        used.add(candidate)
        found.append((number, candidate, title))
    return sorted(found)


def heading_ids(markdown: str) -> set[str]:
    return {anchor for _, anchor, _ in anchors(markdown)}
