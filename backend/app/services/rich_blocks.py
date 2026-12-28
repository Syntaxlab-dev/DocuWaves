"""The blocks of a page (frontend lib/blocks.ts, lib/blockGroups.ts) in the
exports, where no JavaScript runs: static_export.py and the EPUB.

Works on markdown-it's tokens. A marker comment gives the list or paragraph
after it a class; a details, FAQ or columns group becomes real elements,
opened, because an e-reader or paper may not be able to; CSV and charts
become tables, which is the part of a chart that needs no drawing."""
import csv
import html
import io
import re

from markdown_it import MarkdownIt
from markdown_it.rules_core import StateCore
from markdown_it.token import Token

_LISTS = {"steps", "cards", "timeline", "stats", "files", "definitions", "checklist", "values", "gallery"}
_PARAGRAPHS = {"gallery", "compare", "button", "video"}
_MARKER = re.compile(r"^<!--\s*(/?)([a-z]+)\s*-->$", re.IGNORECASE)
_TITLE = re.compile(r"""(?:^|\s)title=(?:"([^"]*)"|'([^']*)'|(\S+))""")
_KEYS = re.compile(r"<code>kbd:([^<]+)</code>", re.IGNORECASE)
_COLOR = re.compile(r"<code>(#(?:[0-9a-f]{6}|[0-9a-f]{8}))</code>", re.IGNORECASE)
RAW = "docuwaves_raw"


def install(md: MarkdownIt) -> None:
    md.core.ruler.push("docuwaves_blocks", _blocks)
    md.add_render_rule(RAW, lambda _r, tokens, idx, _o, _e: tokens[idx].content)
    fence = md.renderer.rules["fence"]

    def with_tables(renderer, tokens, idx, options, env):
        language, _, meta = tokens[idx].info.strip().partition(" ")
        if language == "chart" or (language == "csv" and "table" in meta.split()):
            title = _TITLE.search(meta)
            return _table(tokens[idx].content, next((g for g in title.groups() if g), "") if title else "")
        return fence(tokens, idx, options, env)

    md.add_render_rule("fence", with_tables)


def inline(rendered: str) -> str:
    """`kbd:Ctrl+K` and `#3451b2`, in the finished HTML."""

    def keys(match: re.Match) -> str:
        names = [n for n in re.split(r"(?<=[^+\s])\s*\+\s*(?=.)", match.group(1).strip()) if n]
        return "+".join(f"<kbd>{name}</kbd>" for name in names)

    rendered = _KEYS.sub(keys, rendered)
    return _COLOR.sub(r'<span class="color-swatch" style="background:\1"></span><code>\1</code>', rendered)


def _raw(content: str) -> Token:
    token = Token(RAW, "", 0)
    token.content = content
    token.block = True
    return token


def _marker(token: Token) -> tuple[bool, str] | None:
    if token.type != "html_block":
        return None
    match = _MARKER.match(token.content.strip())
    return (match[1] == "/", match[2].lower()) if match else None


def _blocks(state: StateCore) -> None:
    out: list[Token] = []
    # Open groups: [name, nesting level, heading tag, whether an item is open]
    groups: list[dict] = []
    tokens = state.tokens
    in_title = ""
    for index, token in enumerate(tokens):
        marker = _marker(token)
        after = tokens[index + 1] if index + 1 < len(tokens) else None
        if marker:
            closing, name = marker
            if closing:
                if groups and groups[-1]["name"] == name and groups[-1]["level"] == token.level:
                    group = groups.pop()
                    out.append(_raw("</div></div>\n" if name == "columns" else "</details></div>\n"))
                    del group
                continue
            if name in ("details", "faq", "columns") and _closes(tokens, index, name):
                if name == "columns":
                    groups.append({"name": name, "level": token.level, "tag": ""})
                    out.append(_raw('<div class="columns"><div class="column">\n'))
                elif after is not None and after.type == "heading_open":
                    groups.append({"name": name, "level": token.level, "tag": after.tag, "first": True})
                    out.append(_raw('<div class="folds">\n'))
                continue
            if name == "column" and groups and groups[-1]["name"] == "columns" and groups[-1]["level"] == token.level:
                out.append(_raw('</div><div class="column">\n'))
                continue
            if after is not None and (
                (name in _LISTS and after.type in ("bullet_list_open", "ordered_list_open"))
                or (name in _PARAGRAPHS and after.type == "paragraph_open")
            ):
                after.attrJoin("class", name)
            continue
        group = groups[-1] if groups else None
        if group and group["tag"] and token.level == group["level"] and token.tag == group["tag"]:
            if token.type == "heading_open":
                out.append(_raw(("" if group["first"] else "</details>\n") + '<details open="open"><summary>'))
                group["first"] = False
                in_title = token.tag
                continue
            if token.type == "heading_close" and in_title:
                out.append(_raw("</summary>\n"))
                in_title = ""
                continue
        out.append(token)
    state.tokens = out


def _closes(tokens: list[Token], start: int, name: str) -> bool:
    depth = 0
    for token in tokens[start:]:
        marker = _marker(token)
        if marker is None or marker[1] != name or token.level != tokens[start].level:
            continue
        depth += -1 if marker[0] else 1
        if depth == 0:
            return True
    return False


def _table(source: str, title: str) -> str:
    lines = [line for line in source.strip().splitlines() if line.strip()]
    if not lines:
        return ""
    bare = re.sub(r'"[^"]*"', "", lines[0])
    delimiter = next((d for d in "\t;," if d in bare), ",")
    rows = [
        [cell.strip() for cell in row] for row in csv.reader(io.StringIO("\n".join(lines)), delimiter=delimiter,
                                                             skipinitialspace=True)
    ]
    width = max(len(row) for row in rows)

    def cells(row: list[str], tag: str) -> str:
        return "".join(f"<{tag}>{html.escape(cell)}</{tag}>" for cell in row + [""] * (width - len(row)))

    caption = f"<caption>{html.escape(title)}</caption>" if title else ""
    body = "".join(f"<tr>{cells(row, 'td')}</tr>" for row in rows[1:])
    return f"<table>{caption}<thead><tr>{cells(rows[0], 'th')}</tr></thead><tbody>{body}</tbody></table>\n"


# ---- Questions and answers, for search engines ----

_FAQ = re.compile(r"^<!--\s*faq\s*-->\s*$(.*?)^<!--\s*/faq\s*-->\s*$", re.IGNORECASE | re.MULTILINE | re.DOTALL)
_HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*$")


def faq(markdown: str) -> list[tuple[str, str]]:
    """Every (question, answer in Markdown) of the page's FAQ groups."""
    if "faq" not in markdown.lower():
        return []
    # A group shown as an example inside a code block is none. The longest
    # fence first, so a block that quotes another one goes as a whole.
    without_code = re.sub(r"^(`{3,}|~{3,}).*?^\1[`~]*\s*$", "", markdown, flags=re.MULTILINE | re.DOTALL)
    found: list[tuple[str, str]] = []
    for match in _FAQ.finditer(without_code):
        level, question, answer = "", "", []
        for line in match[1].strip().splitlines():
            heading = _HEADING.match(line)
            if heading and heading[1] == (level or heading[1]):
                if question:
                    found.append((question, "\n".join(answer).strip()))
                level, question, answer = heading[1], heading[2], []
            else:
                answer.append(line)
        if question:
            found.append((question, "\n".join(answer).strip()))
    return [(q, a) for q, a in found if a]
