"""Word documents (.docx), turned into the Markdown the importer already
takes in (services/importer.py): one document uploaded as it is, or any
number of them in a ZIP, in folders or not.

A .docx is a ZIP of XML files. The text is in `word/document.xml`; what a
number in it means -- a heading, a bullet, a link, a picture -- stands in the
files next to it (styles, numbering, relationships). Read here into plain
HTML and from there to Markdown by the same converter as a Confluence page.

WHAT COMES ALONG: headings, paragraphs, bold, italic, struck and monospaced
text, links, nested lists, tables, pictures. WHAT DOES NOT is named in the
preview: footnotes, comments, text boxes, formulas. Tracked changes are taken
as accepted. Colours, fonts and page numbers are the paper's, not the text's.

The document is untrusted. importer.read_archive has already checked the
sizes of the archive it came in; the document's own insides are checked the
same way here, and XML that declares a DOCTYPE or entities is refused (Word
never writes one).
"""
import io
import posixpath
import re
import xml.etree.ElementTree as ET
import zipfile
from html import escape
from urllib.parse import quote

MAX_UNPACKED_BYTES = 200 * 1024 * 1024
_MAX_XML_BYTES = 50 * 1024 * 1024
_MAX_FILES = 5000

_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
_A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
_WP = "{http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing}"
_M = "{http://schemas.openxmlformats.org/officeDocument/2006/math}"
_DC = "{http://purl.org/dc/elements/1.1/}"
_MONO = re.compile(r"consol|courier|mono|menlo|source code", re.IGNORECASE)
_LEFT_BEHIND = {
    f"{_W}footnoteReference": "footnotes",
    f"{_W}endnoteReference": "endnotes",
    f"{_W}commentReference": "comments",
    f"{_W}txbxContent": "text boxes",
    f"{_M}oMath": "formulas",
}


def is_document(data: bytes) -> bool:
    if not data.startswith(b"PK"):
        return False
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            return "word/document.xml" in archive.namelist()
    except zipfile.BadZipFile:
        return False


class _Document:
    def __init__(self, data: bytes) -> None:
        self.archive = zipfile.ZipFile(io.BytesIO(data))
        infos = self.archive.infolist()
        if len(infos) > _MAX_FILES or sum(i.file_size for i in infos) > MAX_UNPACKED_BYTES:
            raise ValueError("unpacks to far more than a document holds")
        self.names = set(self.archive.namelist())
        self.links: dict[str, tuple[str, bool]] = {}  # id -> (target, external)
        for relation in self._children("word/_rels/document.xml.rels"):
            self.links[relation.get("Id", "")] = (relation.get("Target", ""), relation.get("TargetMode") == "External")
        self.headings = self._heading_styles()
        self.ordered = self._numbering()
        self.images: dict[str, str] = {}  # path in the document -> file name
        self.left_behind: set[str] = set()

    def _children(self, name: str) -> list:
        root = self._xml(name)
        return [] if root is None else list(root)

    def _xml(self, name: str) -> ET.Element | None:
        if name not in self.names:
            return None
        with self.archive.open(name) as handle:
            raw = handle.read(_MAX_XML_BYTES + 1)
        if len(raw) > _MAX_XML_BYTES:
            raise ValueError("is too long")
        if b"<!DOCTYPE" in raw or b"<!ENTITY" in raw:
            raise ValueError("declares a DOCTYPE or entities; Word never does")
        return ET.fromstring(raw)

    def _heading_styles(self) -> dict[str, int]:
        """Style id -> heading level. By outline level and not by name: the
        names are translated ("Überschrift 1"), the ids partly too."""
        found: dict[str, int] = {}
        for style in self._children("word/styles.xml"):
            level = style.find(f"{_W}pPr/{_W}outlineLvl")
            name = style.find(f"{_W}name")
            title = name is not None and name.get(f"{_W}val", "").lower() == "title"
            if title:
                found[style.get(f"{_W}styleId", "")] = 1
            elif level is not None and level.get(f"{_W}val", "9").isdigit() and int(level.get(f"{_W}val", "9")) < 6:
                found[style.get(f"{_W}styleId", "")] = int(level.get(f"{_W}val", "0")) + 1
        return found

    def _numbering(self) -> dict[tuple[str, str], bool]:
        """(list id, level) -> whether it counts, or has bullets."""
        root = self._xml("word/numbering.xml")
        if root is None:
            return {}
        kinds: dict[tuple[str, str], bool] = {}
        for abstract in root.findall(f"{_W}abstractNum"):
            for level in abstract.findall(f"{_W}lvl"):
                form = level.find(f"{_W}numFmt")
                counts = form is not None and form.get(f"{_W}val") not in ("bullet", "none")
                kinds[(abstract.get(f"{_W}abstractNumId", ""), level.get(f"{_W}ilvl", "0"))] = counts
        found: dict[tuple[str, str], bool] = {}
        for number in root.findall(f"{_W}num"):
            reference = number.find(f"{_W}abstractNumId")
            target = reference.get(f"{_W}val", "") if reference is not None else ""
            for (abstract_id, level), counts in kinds.items():
                if abstract_id == target:
                    found[(number.get(f"{_W}numId", ""), level)] = counts
        return found

    # ---- Inline ----

    def _image(self, drawing: ET.Element) -> str:
        blip = drawing.find(f".//{_A}blip")
        target, external = self.links.get(blip.get(f"{_R}embed", "") if blip is not None else "", ("", False))
        path = posixpath.normpath(posixpath.join("word", target)) if target and not external else ""
        if path not in self.names:
            self.left_behind.add("a picture that is not in the document")
            return ""
        about = drawing.find(f".//{_WP}docPr")
        alt = (about.get("descr") or "") if about is not None else ""
        name = self.images.setdefault(path, posixpath.basename(path))
        return f'<img src="{escape(name)}" alt="{escape(" ".join(alt.split()))}">'

    def _run(self, run: ET.Element) -> str:
        parts: list[str] = []
        for child in run:
            if child.tag == f"{_W}t":
                parts.append(escape(child.text or ""))
            elif child.tag == f"{_W}tab":
                parts.append(" ")
            elif child.tag in (f"{_W}br", f"{_W}cr") and child.get(f"{_W}type") != "page":
                parts.append("<br>")
            elif child.tag == f"{_W}noBreakHyphen":
                parts.append("-")
            elif child.tag in (f"{_W}drawing", f"{_W}pict") and child.find(f".//{_A}blip") is not None:
                parts.append(self._image(child))
        text = "".join(parts)
        properties = run.find(f"{_W}rPr")
        if properties is None or not text.strip() or text.startswith("<img"):
            return text

        def on(name: str) -> bool:
            element = properties.find(f"{_W}{name}")
            return element is not None and element.get(f"{_W}val", "true") not in ("0", "false", "none")

        if on("vanish"):
            return ""
        fonts = properties.find(f"{_W}rFonts")
        if fonts is not None and _MONO.search(fonts.get(f"{_W}ascii", "")):
            return f"<code>{text}</code>"
        for name, tag in (("strike", "del"), ("i", "em"), ("b", "strong")):
            if on(name):
                text = f"<{tag}>{text}</{tag}>"
        return text

    def _inline(self, element: ET.Element) -> str:
        out: list[str] = []
        for child in element:
            if child.tag == f"{_W}r":
                out.append(self._run(child))
            elif child.tag == f"{_W}hyperlink":
                target, _ = self.links.get(child.get(f"{_R}id", ""), ("", False))
                text = self._inline(child)
                safe = re.match(r"^(https?://|mailto:)", target, re.IGNORECASE)
                out.append(f'<a href="{escape(target)}">{text}</a>' if safe and text else text)
            elif child.tag in (f"{_W}ins", f"{_W}smartTag", f"{_W}fldSimple"):
                out.append(self._inline(child))
            elif child.tag == f"{_W}sdt":
                content = child.find(f"{_W}sdtContent")
                out.append(self._inline(content) if content is not None else "")
        # Word cuts a bold sentence into runs wherever the cursor once
        # stood: "**Im****portant**" would be what is left of it.
        text = "".join(out)
        for tag in ("strong", "em", "del", "code"):
            text = text.replace(f"</{tag}><{tag}>", "")
        return text

    # ---- Blocks ----

    def _table(self, table: ET.Element) -> str:
        rows = []
        for index, row in enumerate(table.findall(f"{_W}tr")):
            cell_tag = "th" if index == 0 else "td"
            cells = []
            for cell in row.findall(f"{_W}tc"):
                texts = [self._inline(p) for p in cell.iter(f"{_W}p")]
                span = cell.find(f"{_W}tcPr/{_W}gridSpan")
                extra = int(span.get(f"{_W}val", "1")) - 1 if span is not None and span.get(f"{_W}val", "1").isdigit() else 0
                cells.append(f"<{cell_tag}>{'<br>'.join(t for t in texts if t.strip())}</{cell_tag}>")
                cells += [f"<{cell_tag}></{cell_tag}>"] * min(extra, 50)
            rows.append(f"<tr>{''.join(cells)}</tr>")
        return f"<table>{''.join(rows)}</table>"

    def _list_place(self, properties: ET.Element | None) -> tuple[int, bool] | None:
        number = properties.find(f"{_W}numPr") if properties is not None else None
        if number is None:
            return None
        identity, level = number.find(f"{_W}numId"), number.find(f"{_W}ilvl")
        list_id = identity.get(f"{_W}val", "0") if identity is not None else "0"
        depth = level.get(f"{_W}val", "0") if level is not None else "0"
        if list_id == "0" or not depth.isdigit():
            return None
        return min(int(depth), 8), self.ordered.get((list_id, depth), False)

    def html(self) -> str:
        root = self._xml("word/document.xml")
        body = root.find(f"{_W}body") if root is not None else None
        if body is None:
            raise ValueError("has no text")
        for element in body.iter():
            if element.tag in _LEFT_BEHIND:
                self.left_behind.add(_LEFT_BEHIND[element.tag])
        out: list[str] = []
        open_lists: list[str] = []  # "ul" / "ol", outermost first

        def close(depth: int) -> None:
            while len(open_lists) > depth:
                out.append(f"</li></{open_lists.pop()}>")

        def blocks(parent: ET.Element):
            for child in parent:
                if child.tag == f"{_W}sdt":
                    content = child.find(f"{_W}sdtContent")
                    if content is not None:
                        yield from blocks(content)
                else:
                    yield child

        for block in blocks(body):
            if block.tag == f"{_W}tbl":
                close(0)
                out.append(self._table(block))
                continue
            if block.tag != f"{_W}p":
                continue
            properties = block.find(f"{_W}pPr")
            text = self._inline(block)
            if not text.strip():
                continue
            style = properties.find(f"{_W}pStyle") if properties is not None else None
            level = self.headings.get(style.get(f"{_W}val", ""), 0) if style is not None else 0
            if level:
                close(0)
                plain = re.sub(r"</?(strong|em)>", "", text)
                out.append(f"<h{level}>{plain}</h{level}>")
                continue
            place = self._list_place(properties)
            if place is None:
                close(0)
                out.append(f"<p>{text}</p>")
                continue
            depth, tag = min(place[0], len(open_lists)) + 1, "ol" if place[1] else "ul"
            close(depth)
            if len(open_lists) == depth and open_lists[-1] != tag:
                close(depth - 1)
            if len(open_lists) == depth:
                out.append("</li><li>")
            else:
                out.append(f"<{tag}><li>")
                open_lists.append(tag)
            out.append(text)
        close(0)
        return "".join(out)

    def title(self) -> str:
        properties = self._xml("docProps/core.xml")
        element = properties.find(f"{_DC}title") if properties is not None else None
        return " ".join((element.text or "").split()) if element is not None else ""


def _one(path: str, data: bytes, notes: list[str]) -> dict[str, bytes]:
    from app.services.import_confluence import _markdown

    document = _Document(data)
    base = path[: -len(".docx")]
    markdown = _markdown(document.html())
    files: dict[str, bytes] = {}
    # Every document calls its first picture image1.png, so each gets a
    # folder of its own.
    folder = posixpath.basename(base)
    for inside, name in document.images.items():
        files[f"{base}/{name}"] = document.archive.read(inside)
        markdown = markdown.replace(f"]({name})", f"]({quote(folder)}/{name})")
    if not re.search(r"^# ", markdown, re.MULTILINE) and document.title():
        markdown = f"# {document.title()}\n\n{markdown}"
    files[f"{base}.md"] = markdown.encode()
    if document.left_behind:
        notes.append(f"{path}: not taken over: {', '.join(sorted(document.left_behind))}")
    return files


def convert(files: dict[str, bytes]) -> tuple[dict[str, bytes], list[str]]:
    """Replaces every .docx by its Markdown and its pictures. A document
    that cannot be read is named and left out; the others come along."""
    out: dict[str, bytes] = {}
    notes: list[str] = []
    for path, data in files.items():
        if not path.lower().endswith(".docx"):
            out[path] = data
            continue
        try:
            out.update(_one(path, data, notes))
        except (ValueError, KeyError, zipfile.BadZipFile, ET.ParseError, RuntimeError) as exc:
            notes.append(f"{path}: could not be read as a Word document ({exc})")
    return out, notes
