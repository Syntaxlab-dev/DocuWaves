"""A project as ONE file: a Word document, or an HTML page that needs
nothing but a browser.

For whoever is not going to open a website or unpack a zip: an authority
that wants the manual as a document, a customer whose machine has no
network. What is in it is what services/project_export.py puts into the
other formats -- the published pages of one version, in the sidebar's order,
snippets filled in.

ONE WAY THROUGH THE TEXT. Both start from the HTML the static export makes
(services/static_export.py), so callouts, tabs, folds and charts arrive as
they do there. The HTML file is that with its styles and pictures inside.
The Word file is made by walking the same HTML and writing the parts of
WordprocessingML that say the same thing, with Word's own heading styles --
which is what gives the reader Word's navigation and table of contents.
Written by hand rather than with a library: a dozen elements are used, and
the format is a zip of XML.

LINKS between pages lead to the place in the same file; links to the rest of
the site become absolute when PUBLIC_BASE_URL is set, and plain text in Word
otherwise.
"""
import base64
import html
import io
import posixpath
import re
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import unquote
from xml.sax.saxutils import escape, quoteattr

from bs4 import BeautifulSoup, Comment, NavigableString, Tag

from app.services import content_versions, image_sizes, project_export, site_languages, static_export
from app.settings import settings

#: A picture larger than this stays out of the file; its description stays in.
MAX_IMAGE_BYTES = 8 * 1024 * 1024
#: All pictures together. Past it, the rest are named instead of shown: a
#: mail server would refuse the file, and memory is held while it is built.
MAX_IMAGES_TOTAL = 80 * 1024 * 1024

_MEDIA = {
    ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif",
    ".webp": "image/webp", ".svg": "image/svg+xml", ".avif": "image/avif",
}
_WORD_IMAGES = {".png", ".jpg", ".jpeg", ".gif"}


class _Pictures:
    """The project's images, by the path a page writes. Only files inside
    the project's own folder: `../../other/x.png` finds nothing."""

    def __init__(self, project_slug: str, version: str):
        self.root = content_versions.content_dir(project_slug, version).resolve()
        self.used = 0

    def find(self, category: str, src: str, allowed) -> Path | None:
        if not src or re.match(r"^(?:[a-z][a-z0-9+.-]*:|/)", src, re.IGNORECASE):
            return None
        path = (self.root / category / unquote(src.split("#")[0].split("?")[0])).resolve()
        if not path.is_relative_to(self.root) or not path.is_file() or path.suffix.lower() not in allowed:
            return None
        size = path.stat().st_size
        if size > MAX_IMAGE_BYTES or self.used + size > MAX_IMAGES_TOTAL:
            return None
        self.used += size
        return path


def _anchor(page_slug: str) -> str:
    return f"page-{page_slug}"


def _point_inside(soup: BeautifulSoup, project_slug: str, page_slug: str, known: set[str]) -> None:
    """Every link to a page of this file becomes a link inside it."""
    for link in soup.find_all("a", href=True):
        href = link["href"]
        site = re.match(r"^/p/([^/#?]+)(?:/[^/#?]+)?/pages/([^/#?]+)", href)
        file = re.match(r"^(?![a-z][a-z0-9+.-]*:|/|#)([^#?]+)\.md(?:[#?].*)?$", href, re.IGNORECASE)
        target = None
        if href.startswith("#"):
            target = page_slug
        elif site and site.group(1) == project_slug:
            target = site.group(2)
        elif file:
            target = posixpath.basename(file.group(1))
        if target in known:
            link["href"] = f"#{_anchor(target)}"
        elif href.startswith("/") and settings.public_base_url:
            link["href"] = settings.public_base_url + href
        elif not re.match(r"^(https?:|mailto:|tel:)", href, re.IGNORECASE):
            del link["href"]


def _bodies(project: dict, found, language: str):
    """(category, page, its HTML as a tree) for every page, in order."""
    md = static_export._renderer()
    known = {page["slug"] for _, pages in found for page in pages}
    for category, pages in found:
        for page in pages:
            rendered = static_export._badges(
                static_export._callouts(md.render(page["markdown_content"]), page["language"] or language)
            )
            soup = BeautifulSoup(rendered, "html.parser")
            _point_inside(soup, project["slug"], page["slug"], known)
            yield category, page, soup


def _title(project: dict, version: str) -> str:
    shown = version and version != content_versions.default_version(project["slug"])
    return project["name"] + (f" ({version})" if shown else "")


# ---- One HTML file ----

_HTML_EXTRA = """nav.contents{max-width:800px;margin:0 auto}nav.contents ul{list-style:none;padding-left:0}
main.wide>section{border-top:1px solid var(--border);margin-top:40px;padding-top:8px}
@media print{nav.contents a{color:inherit}main.wide>section{break-before:page;border:0}}
"""


def html_file(project: dict, language: str, version: str) -> tuple[bytes, int]:
    """(the file, how many pages are in it)."""
    found = project_export.chapters(project, language, version)
    language = language or site_languages.default_language() or "en"
    pictures = _Pictures(project["slug"], version)
    sections, contents, count, current = [], [], 0, None
    for category, page, soup in _bodies(project, found, language):
        if category is not current:
            if current is not None:
                contents.append("</ul>")
            contents.append(f"<h2>{html.escape(category['name'])}</h2><ul>")
            current = category
        for image in soup.find_all("img"):
            src = image.get("src", "")
            path = pictures.find(category["slug"], src, _MEDIA)
            if path is not None:
                encoded = base64.b64encode(path.read_bytes()).decode()
                image["src"] = f"data:{_MEDIA[path.suffix.lower()]};base64,{encoded}"
            elif not re.match(r"^https?:", src):
                image.replace_with(image.get("alt", ""))
        anchor = html.escape(_anchor(page["slug"]))
        title = html.escape(page["title"])
        contents.append(f'<li><a href="#{anchor}">{title}</a></li>')
        sections.append(
            f'<section id="{anchor}" lang="{html.escape(page["language"] or language)}"><h1>{title}</h1>\n{soup}</section>'
        )
        count += 1
    if contents:
        contents.append("</ul>")
    title = html.escape(_title(project, version))
    description = f"<p>{html.escape(project['description'])}</p>" if project.get("description") else ""
    document = (
        f'<!doctype html>\n<html lang="{html.escape(language)}">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        # Whatever a page's author wrote, this file runs nothing and calls
        # nobody but the picture addresses in it.
        '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; '
        'img-src data: https: http:">\n'
        f"<title>{title}</title>\n<style>{static_export._STYLE}{_HTML_EXTRA}</style>\n</head>\n<body>\n"
        f'<main class="wide"><h1>{title}</h1>{description}\n<nav class="contents">{"".join(contents)}</nav>\n'
        + "\n".join(sections)
        + "</main>\n</body>\n</html>\n"
    )
    return document.encode("utf-8"), count


# ---- Word ----

_W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
_R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_XML = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
_EMU_PER_PIXEL = 9525
_TEXT_WIDTH_PX = 600
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")
_BLOCKS = {
    "p", "div", "section", "article", "aside", "figure", "figcaption", "blockquote", "pre", "ul", "ol", "li", "dl",
    "dt", "dd", "table", "hr", "h1", "h2", "h3", "h4", "h5", "h6", "details", "summary",
}

_CONTENT_TYPES = (
    _XML + '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
    '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
    '<Default Extension="xml" ContentType="application/xml"/><Default Extension="png" ContentType="image/png"/>'
    '<Default Extension="jpg" ContentType="image/jpeg"/><Default Extension="jpeg" ContentType="image/jpeg"/>'
    '<Default Extension="gif" ContentType="image/gif"/>'
    '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.'
    'wordprocessingml.document.main+xml"/>'
    '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.'
    'wordprocessingml.styles+xml"/>'
    '<Override PartName="/word/numbering.xml" ContentType="application/vnd.openxmlformats-officedocument.'
    'wordprocessingml.numbering+xml"/>'
    '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.'
    'core-properties+xml"/></Types>'
)
_ROOT_RELS = (
    _XML + '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    f'<Relationship Id="rId1" Type="{_REL}/officeDocument" Target="word/document.xml"/>'
    '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/'
    'core-properties" Target="docProps/core.xml"/></Relationships>'
)


def _style(identifier: str, name: str, paragraph: str = "", run: str = "", based: str = "Normal", kind="paragraph") -> str:
    return (
        f'<w:style w:type="{kind}" w:styleId="{identifier}"><w:name w:val="{name}"/>'
        + (f'<w:basedOn w:val="{based}"/>' if based else "")
        + '<w:qFormat/>'
        + (f"<w:pPr>{paragraph}</w:pPr>" if paragraph else "")
        + (f"<w:rPr>{run}</w:rPr>" if run else "")
        + "</w:style>"
    )


def _styles(language: str) -> str:
    code = '<w:rFonts w:ascii="Consolas" w:hAnsi="Consolas" w:cs="Consolas"/>'
    sizes = (36, 30, 26, 24, 22, 22)
    headings = "".join(
        _style(
            f"Heading{n}", f"heading {n}",
            f'<w:keepNext/><w:spacing w:before="{320 - n * 30}" w:after="100"/><w:outlineLvl w:val="{n - 1}"/>',
            f'<w:b/><w:color w:val="1F2A44"/><w:sz w:val="{size}"/>',
        )
        for n, size in enumerate(sizes, 1)
    )
    border = "".join(f'<w:{s} w:val="single" w:sz="4" w:space="0" w:color="BFC5CE"/>' for s in
                     ("top", "left", "bottom", "right", "insideH", "insideV"))
    return (
        _XML + f'<w:styles xmlns:w="{_W}"><w:docDefaults><w:rPrDefault><w:rPr>'
        '<w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" w:cs="Calibri"/><w:sz w:val="22"/>'
        f"<w:lang w:val={quoteattr(language)}/></w:rPr></w:rPrDefault>"
        '<w:pPrDefault><w:pPr><w:spacing w:after="120" w:line="271" w:lineRule="auto"/></w:pPr></w:pPrDefault>'
        "</w:docDefaults>"
        '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/><w:qFormat/></w:style>'
        + _style("Title", "Title", '<w:spacing w:after="200"/>', '<w:b/><w:color w:val="1F2A44"/><w:sz w:val="52"/>')
        + headings
        + _style("Code", "Code", '<w:shd w:val="clear" w:fill="F3F5F8"/><w:spacing w:after="0" w:line="240" '
                 'w:lineRule="auto"/>', f'{code}<w:sz w:val="18"/>')
        + _style("Quote", "Quote", '<w:pBdr><w:left w:val="single" w:sz="18" w:space="8" w:color="BFC5CE"/></w:pBdr>'
                 '<w:ind w:left="240"/>', '<w:color w:val="4B5563"/>')
        + _style("Callout", "Callout", '<w:pBdr><w:left w:val="single" w:sz="24" w:space="8" w:color="2563EB"/></w:pBdr>'
                 '<w:shd w:val="clear" w:fill="F3F5F8"/><w:ind w:left="240"/>')
        + _style("Hyperlink", "Hyperlink", "", '<w:color w:val="0B57D0"/><w:u w:val="single"/>', "", "character")
        + '<w:style w:type="table" w:styleId="Grid"><w:name w:val="Table Grid"/><w:tblPr>'
        f"<w:tblBorders>{border}</w:tblBorders><w:tblCellMar><w:left w:w=\"100\" w:type=\"dxa\"/>"
        '<w:right w:w="100" w:type="dxa"/></w:tblCellMar></w:tblPr></w:style></w:styles>'
    )


class _Word:
    """The document while it is being written."""

    def __init__(self, pictures: _Pictures):
        self.pictures = pictures
        self.category = ""
        self.parts: list[str] = []
        self.relations: list[str] = []
        self.media: list[tuple[str, Path]] = []
        self.numbered = 0  # how many ordered lists, each of which starts at 1
        self.marks = 0

    # -- paragraphs --

    def paragraph(self, runs: str, style: str = "", extra: str = "") -> None:
        properties = (f'<w:pStyle w:val="{style}"/>' if style else "") + extra
        self.parts.append(f"<w:p>{f'<w:pPr>{properties}</w:pPr>' if properties else ''}{runs}</w:p>")

    def heading(self, text: str, level: int, anchor: str = "") -> None:
        runs = _run(text)
        if anchor:
            self.marks += 1
            runs = (
                f'<w:bookmarkStart w:id="{self.marks}" w:name={quoteattr(_bookmark(anchor))}/>{runs}'
                f'<w:bookmarkEnd w:id="{self.marks}"/>'
            )
        self.paragraph(runs, f"Heading{min(level, 6)}")

    # -- blocks --

    def blocks(self, node: Tag, style: str = "", extra: str = "") -> None:
        """The children of a block: text between blocks is a paragraph too."""
        loose: list = []

        def flush() -> None:
            runs = "".join(self.inline(child) for child in loose)
            if re.sub(r"<[^>]+>", "", runs).strip() or "<w:drawing" in runs:
                self.paragraph(runs, style, extra)
            loose.clear()

        for child in node.children:
            if isinstance(child, Comment):
                continue
            if isinstance(child, Tag) and (child.name in _BLOCKS or child.find(list(_BLOCKS))):
                flush()
                self.block(child, style, extra)
            else:
                loose.append(child)
        flush()

    def block(self, node: Tag, style: str, extra: str) -> None:
        name = node.name
        if name[0] == "h" and name[1:].isdigit():
            # Below the page's own title, which is a level-2 heading here.
            self.heading(node.get_text(" ", strip=True), int(name[1:]) + 1)
        elif name == "pre":
            for line in (node.get_text().rstrip("\n") or " ").split("\n"):
                self.paragraph(_run(line), "Code", extra)
            self.paragraph("", "", '<w:spacing w:after="60" w:line="120" w:lineRule="exact"/>')
        elif name in ("ul", "ol"):
            self.list(node, 0)
        elif name == "table":
            self.table(node)
        elif name == "hr":
            self.paragraph("", "", '<w:pBdr><w:bottom w:val="single" w:sz="6" w:space="1" w:color="BFC5CE"/></w:pBdr>')
        elif name == "blockquote":
            self.blocks(node, "Quote")
        elif name == "aside":
            self.blocks(node, "Callout")
        elif name == "summary":
            self.paragraph(self.inline(node, "<w:b/>"), style, extra)
        else:
            self.blocks(node, style, extra)

    def list(self, node: Tag, level: int) -> None:
        if node.name == "ol":
            self.numbered += 1
            number = self.numbered + 1
        else:
            number = 1
        first = f'<w:numPr><w:ilvl w:val="{min(level, 8)}"/><w:numId w:val="{number}"/></w:numPr>'
        after = f'<w:ind w:left="{360 * (min(level, 8) + 1)}"/>'
        for item in node.find_all("li", recursive=False):
            marked = False
            loose: list = []

            def flush(loose=loose) -> None:
                nonlocal marked
                runs = "".join(self.inline(child) for child in loose)
                loose.clear()
                if re.sub(r"<[^>]+>", "", runs).strip() or "<w:drawing" in runs:
                    self.paragraph(runs, "", after if marked else first)
                    marked = True

            for child in item.children:
                if isinstance(child, Tag) and child.name in ("ul", "ol"):
                    flush()
                    self.list(child, level + 1)
                elif isinstance(child, Tag) and child.name == "p":
                    flush()
                    loose.extend(child.children)
                    flush()
                elif isinstance(child, Tag) and child.name in _BLOCKS:
                    flush()
                    self.block(child, "", after)
                else:
                    loose.append(child)
            flush()

    def table(self, node: Tag) -> None:
        rows = [[c for c in row.find_all(["th", "td"], recursive=False)] for row in node.find_all("tr")]
        columns = max((len(row) for row in rows), default=0)
        if not columns:
            return
        width = 9000 // columns
        written = []
        for index, row in enumerate(rows):
            cells = []
            for position in range(columns):
                cell = row[position] if position < len(row) else None
                head = cell is not None and cell.name == "th"
                runs = self.inline(cell, "<w:b/>" if head else "") if cell is not None else ""
                shade = '<w:shd w:val="clear" w:fill="F3F5F8"/>' if head else ""
                cells.append(
                    f'<w:tc><w:tcPr><w:tcW w:w="{width}" w:type="dxa"/>{shade}</w:tcPr>'
                    f'<w:p><w:pPr><w:spacing w:before="40" w:after="40"/></w:pPr>{runs}</w:p></w:tc>'
                )
            # The first row again on every page a long table runs over.
            header = "<w:trPr><w:tblHeader/></w:trPr>" if index == 0 and node.find("th") else ""
            written.append(f"<w:tr>{header}{''.join(cells)}</w:tr>")
        grid = f'<w:gridCol w:w="{width}"/>' * columns
        self.parts.append(
            '<w:tbl><w:tblPr><w:tblStyle w:val="Grid"/><w:tblW w:w="5000" w:type="pct"/></w:tblPr>'
            f"<w:tblGrid>{grid}</w:tblGrid>{''.join(written)}</w:tbl>"
        )
        self.paragraph("", "", '<w:spacing w:after="60"/>')

    # -- inside a paragraph --

    def inline(self, node, properties: str = "") -> str:
        if isinstance(node, Comment):
            return ""
        if isinstance(node, NavigableString):
            text = re.sub(r"\s+", " ", str(node))
            return _run(text, properties) if text else ""
        name = node.name
        if name == "br":
            return "<w:r><w:br/></w:r>"
        if name == "img":
            return self.image(node, properties)
        if name == "input":
            return _run("\u2611 " if node.has_attr("checked") else "\u2610 ", properties)
        added = {
            "strong": "<w:b/>", "b": "<w:b/>", "em": "<w:i/>", "i": "<w:i/>", "s": "<w:strike/>", "del": "<w:strike/>",
            "code": '<w:rFonts w:ascii="Consolas" w:hAnsi="Consolas" w:cs="Consolas"/><w:sz w:val="20"/>',
            "sub": '<w:vertAlign w:val="subscript"/>', "sup": '<w:vertAlign w:val="superscript"/>',
        }.get(name, "")
        if name == "a" and node.get("href"):
            inner = "".join(self.inline(c, '<w:rStyle w:val="Hyperlink"/>' + properties) for c in node.children)
            href = node["href"]
            if href.startswith("#"):
                return f"<w:hyperlink w:anchor={quoteattr(_bookmark(href[1:]))}>{inner}</w:hyperlink>"
            return f'<w:hyperlink r:id="{self.relation("hyperlink", href, True)}">{inner}</w:hyperlink>'
        if added and added not in properties:
            properties += added
        return "".join(self.inline(child, properties) for child in node.children)

    def relation(self, kind: str, target: str, external: bool = False) -> str:
        identifier = f"rIdX{len(self.relations) + 1}"
        mode = ' TargetMode="External"' if external else ""
        self.relations.append(
            f'<Relationship Id="{identifier}" Type="{_REL}/{kind}" Target={quoteattr(_CONTROL.sub("", target))}{mode}/>'
        )
        return identifier

    def image(self, node: Tag, properties: str) -> str:
        alt = node.get("alt", "")
        path = self.pictures.find(self.category, node.get("src", ""), _WORD_IMAGES)
        size = image_sizes.size_of(path) if path is not None else None
        if path is None or not size or not all(size):
            return _run(f"[{alt}]", properties) if alt else ""
        width, height = size
        if width > _TEXT_WIDTH_PX:
            width, height = _TEXT_WIDTH_PX, max(1, round(height * _TEXT_WIDTH_PX / width))
        number = len(self.media) + 1
        name = f"image{number}{path.suffix.lower()}"
        self.media.append((name, path))
        relation = self.relation("image", f"media/{name}")
        extent = f'cx="{width * _EMU_PER_PIXEL}" cy="{height * _EMU_PER_PIXEL}"'
        described = f'id="{number}" name="{name}" descr={quoteattr(_CONTROL.sub("", alt))}'
        return (
            f'<w:r><w:drawing><wp:inline distT="0" distB="0" distL="0" distR="0"><wp:extent {extent}/>'
            f"<wp:docPr {described}/><a:graphic><a:graphicData "
            'uri="http://schemas.openxmlformats.org/drawingml/2006/picture"><pic:pic><pic:nvPicPr>'
            f'<pic:cNvPr {described}/><pic:cNvPicPr/></pic:nvPicPr><pic:blipFill><a:blip r:embed="{relation}"/>'
            f"<a:stretch><a:fillRect/></a:stretch></pic:blipFill><pic:spPr><a:xfrm><a:off x=\"0\" y=\"0\"/><a:ext {extent}/>"
            '</a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr></pic:pic></a:graphicData></a:graphic>'
            "</wp:inline></w:drawing></w:r>"
        )

    def numbering(self) -> str:
        def levels(kind: str, signs: tuple[str, ...]) -> str:
            return "".join(
                f'<w:lvl w:ilvl="{n}"><w:start w:val="1"/><w:numFmt w:val="{kind}"/>'
                f'<w:lvlText w:val="{signs[n % len(signs)].replace("#", f"%{n + 1}")}"/><w:lvlJc w:val="left"/>'
                f'<w:pPr><w:ind w:left="{360 * (n + 1)}" w:hanging="360"/></w:pPr></w:lvl>'
                for n in range(9)
            )

        lists = '<w:num w:numId="1"><w:abstractNumId w:val="0"/></w:num>' + "".join(
            f'<w:num w:numId="{n + 1}"><w:abstractNumId w:val="1"/>'
            + "".join(f'<w:lvlOverride w:ilvl="{i}"><w:startOverride w:val="1"/></w:lvlOverride>' for i in range(9))
            + "</w:num>"
            for n in range(1, self.numbered + 1)
        )
        return (
            _XML + f'<w:numbering xmlns:w="{_W}">'
            f'<w:abstractNum w:abstractNumId="0"><w:multiLevelType w:val="hybridMultilevel"/>'
            f'{levels("bullet", ("\u2022", "\u2013", "\u25aa"))}</w:abstractNum>'
            f'<w:abstractNum w:abstractNumId="1"><w:multiLevelType w:val="multilevel"/>{levels("decimal", ("#.",))}'
            f"</w:abstractNum>{lists}</w:numbering>"
        )


def _run(text: str, properties: str = "") -> str:
    text = _CONTROL.sub("", text)
    # Word wants these in the order the schema lists them.
    order = ("rStyle", "rFonts", "w:b/", "w:i/", "strike", "w:sz", "vertAlign")
    found = re.findall(r"<w:[^>]*/>", properties)
    found.sort(key=lambda e: next((i for i, name in enumerate(order) if name in e), len(order)))
    return (
        f"<w:r>{f'<w:rPr>{"".join(found)}</w:rPr>' if found else ''}"
        f'<w:t xml:space="preserve">{escape(text)}</w:t></w:r>'
    )


def _bookmark(anchor: str) -> str:
    """Word allows 40 characters, letters, digits and underscores."""
    return re.sub(r"\W", "_", anchor)[:40]


def word_file(project: dict, language: str, version: str, now: datetime | None = None) -> tuple[bytes, int]:
    """(the .docx, how many pages are in it)."""
    found = project_export.chapters(project, language, version)
    language = language or site_languages.default_language() or "en"
    word = _Word(_Pictures(project["slug"], version))
    title = _title(project, version)
    word.paragraph(_run(title), "Title")
    if project.get("description"):
        word.paragraph(_run(project["description"]))
    # Filled in by Word itself: it knows the page numbers, this does not.
    # Until then it shows the sentence in the middle.
    hint = (
        "Inhaltsverzeichnis: hier klicken und F9 drücken" if language.startswith("de")
        else "Table of contents: click here and press F9"
    )
    word.parts.append(
        '<w:p><w:r><w:fldChar w:fldCharType="begin"/></w:r><w:r><w:instrText xml:space="preserve"> TOC \\o "1-2" \\h \\z '
        f'</w:instrText></w:r><w:r><w:fldChar w:fldCharType="separate"/></w:r>{_run(hint)}'
        '<w:r><w:fldChar w:fldCharType="end"/></w:r></w:p>'
    )
    count, current = 0, None
    for category, page, soup in _bodies(project, found, language):
        if category is not current:
            word.parts.append('<w:p><w:r><w:br w:type="page"/></w:r></w:p>')
            word.heading(category["name"], 1)
            current = category
        word.category = category["slug"]
        word.heading(page["title"], 2, _anchor(page["slug"]))
        word.blocks(soup)
        count += 1

    document = (
        _XML + f'<w:document xmlns:w="{_W}" xmlns:r="{_R}" '
        'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" '
        'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        'xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture"><w:body>'
        + "".join(word.parts)
        + '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1300" w:right="1300" w:bottom="1300" '
        'w:left="1300" w:header="700" w:footer="700" w:gutter="0"/></w:sectPr></w:body></w:document>'
    )
    stamp = (now or datetime.now(timezone.utc)).strftime("%Y-%m-%dT%H:%M:%SZ")
    core = (
        _XML + '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
        'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" '
        'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
        f"<dc:title>{escape(_CONTROL.sub('', title))}</dc:title><dc:language>{escape(language)}</dc:language>"
        f'<dcterms:modified xsi:type="dcterms:W3CDTF">{stamp}</dcterms:modified></cp:coreProperties>'
    )
    relations = (
        _XML + '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        f'<Relationship Id="rId1" Type="{_REL}/styles" Target="styles.xml"/>'
        f'<Relationship Id="rId2" Type="{_REL}/numbering" Target="numbering.xml"/>'
        + "".join(word.relations)
        + "</Relationships>"
    )
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", _CONTENT_TYPES)
        archive.writestr("_rels/.rels", _ROOT_RELS)
        archive.writestr("docProps/core.xml", core)
        archive.writestr("word/document.xml", document)
        archive.writestr("word/styles.xml", _styles(language))
        archive.writestr("word/numbering.xml", word.numbering())
        archive.writestr("word/_rels/document.xml.rels", relations)
        for name, path in word.media:
            archive.write(path, f"word/media/{name}")
    return buffer.getvalue(), count
