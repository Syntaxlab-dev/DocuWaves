"""A project as one Word or HTML file (services/export_single.py)."""
import io
import struct
import zipfile
import zlib
from xml.etree import ElementTree

import pytest

from app.services import content_sync, projects_store
from tests.test_teamwork import world, write  # noqa: F401 -- the fixture

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def png(width=4, height=2):
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    return (
        b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(b"\0" * (width + 1) * height)) + chunk(b"IEND", b"")
    )


TEXT = """---
order: 0
published: true
title: Everything & more
---

## A part

Some **bold**, *slanted* and `code` with [B](b.md), [web](https://example.org/?a=1&b=2) and [gone](/p/other/pages/x).

1. one
2. two
   - inside

> [!WARNING]
> Careful.

| Name | Value |
| --- | --- |
| a | **1** |

```bash
line one
  line two
```

![A picture](../assets/pic.png) ![](../../wiki/assets/x.png)

<script>alert(1)</script>
"""


@pytest.fixture
def client(world):  # noqa: F811
    write(world["content"], "docs/guide/all.md", TEXT)
    (world["content"] / "docs/assets/pic.png").write_bytes(png())
    content_sync.full_sync()
    return world["client"]


def test_word(client):
    answer = client.get("/api/public/projects/docs/export/word")
    assert answer.status_code == 200 and answer.headers["content-disposition"].endswith('"docs.docx"')
    archive = zipfile.ZipFile(io.BytesIO(answer.content))
    for name in archive.namelist():
        if name.endswith((".xml", ".rels")):
            ElementTree.fromstring(archive.read(name))
    root = ElementTree.fromstring(archive.read("word/document.xml"))
    paragraphs = [
        ((p.find(f"{W}pPr/{W}pStyle").get(f"{W}val") if p.find(f"{W}pPr/{W}pStyle") is not None else ""),
         "".join(t.text or "" for t in p.iter(f"{W}t")))
        for p in root.iter(f"{W}p")
    ]
    assert ("Title", "Docs") in paragraphs and ("Heading1", "Guide") in paragraphs
    assert ("Heading2", "Everything & more") in paragraphs and ("Heading3", "A part") in paragraphs
    assert ("Code", "  line two") in paragraphs
    assert any(style == "Callout" and "Careful." in text for style, text in paragraphs)
    levels = [n.get(f"{W}val") for n in root.iter(f"{W}ilvl")]
    assert levels == ["0", "0", "1"]
    # A link to another page leads to its place, one to the web to the web.
    marks = {b.get(f"{W}name") for b in root.iter(f"{W}bookmarkStart")}
    assert {h.get(f"{W}anchor") for h in root.iter(f"{W}hyperlink")} - {None} <= marks
    relations = archive.read("word/_rels/document.xml.rels").decode()
    assert "https://example.org/?a=1&amp;b=2" in relations and "/p/other" not in relations
    # The project's own picture, and nothing from outside its folder.
    assert [n for n in archive.namelist() if "media" in n] == ["word/media/image1.png"]


def test_one_html_file(client):
    answer = client.get("/api/public/projects/docs/export/html")
    text = answer.text
    assert answer.headers["content-disposition"].endswith('"docs.html"')
    assert 'id="page-all"' in text and 'href="#page-b"' in text and 'href="#page-all"' in text
    assert "data:image/png;base64," in text and "../assets" not in text
    assert "<script" not in text and "default-src 'none'" in text


def test_nothing_to_export(client):
    project = projects_store.get_project_by_slug("docs")
    from app.services import export_single

    data, pages = export_single.word_file(project, "", "nope")
    assert pages == 0 and data
