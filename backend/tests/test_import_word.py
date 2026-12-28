"""Word documents as an import: what a .docx says becomes Markdown, and what
cannot come along is named."""
import io
import zipfile

import pytest

from app.services import import_word, importer

W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
NS = (
    f'{W} xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
    'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
    'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"'
)
PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 20


def run(text, properties=""):
    return f'<w:r><w:rPr>{properties}</w:rPr><w:t xml:space="preserve">{text}</w:t></w:r>'


def paragraph(content, properties=""):
    return f"<w:p><w:pPr>{properties}</w:pPr>{content}</w:p>"


def item(text, level, number):
    return paragraph(run(text), f'<w:numPr><w:ilvl w:val="{level}"/><w:numId w:val="{number}"/></w:numPr>')


def docx(body, title="", prefix=""):
    level = '<w:lvl w:ilvl="{}"><w:numFmt w:val="{}"/></w:lvl>'
    files = {
        "word/document.xml": f"{prefix}<w:document {NS}><w:body>{body}</w:body></w:document>",
        "word/styles.xml": f'<w:styles {W}><w:style w:styleId="berschrift1"><w:name w:val="heading 1"/>'
        '<w:pPr><w:outlineLvl w:val="0"/></w:pPr></w:style><w:style w:styleId="berschrift2">'
        '<w:pPr><w:outlineLvl w:val="1"/></w:pPr></w:style></w:styles>',
        "word/numbering.xml": f'<w:numbering {W}><w:abstractNum w:abstractNumId="0">'
        + level.format(0, "bullet") + level.format(1, "decimal")
        + '</w:abstractNum><w:num w:numId="5"><w:abstractNumId w:val="0"/></w:num></w:numbering>',
        "word/_rels/document.xml.rels": '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="r1" Target="https://example.com/a?b=1&amp;c=2" TargetMode="External"/>'
        '<Relationship Id="r2" Target="media/image1.png"/>'
        '<Relationship Id="r3" Target="javascript:alert(1)" TargetMode="External"/></Relationships>',
        "word/media/image1.png": PNG,
        "docProps/core.xml": '<p xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>'
        f"{title}</dc:title></p>",
    }
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return buffer.getvalue()


def markdown(body, **kwargs):
    files, notes = import_word.convert({"Ordner/Mein Text.docx": docx(body, **kwargs)})
    return files["Ordner/Mein Text.md"].decode(), files, notes


HEADING = '<w:pStyle w:val="berschrift1"/>'


def test_text_with_its_marks():
    text, _, notes = markdown(
        paragraph(run("Titel", "<w:b/>"), HEADING)
        + paragraph(run("Im", "<w:b/>") + run("portant", "<w:b/>") + run(" and ") + run("ls -l", '<w:rFonts w:ascii="Consolas"/>'))
        + paragraph(run("nicht fett", '<w:b w:val="0"/>'))
        + paragraph(f'<w:hyperlink r:id="r1">{run("Link")}</w:hyperlink> <w:hyperlink r:id="r3">{run("Falle")}</w:hyperlink>')
        + paragraph(f"<w:ins>{run('neu')}</w:ins><w:del><w:r><w:delText>alt</w:delText></w:r></w:del>")
    )
    assert text.startswith("# Titel\n")
    assert "**Important** and `ls -l`" in text
    assert "\nnicht fett\n" in text
    assert "[Link](https://example.com/a?b=1&c=2)" in text
    assert "Falle" in text and "javascript" not in text
    assert "neu" in text and "alt" not in text
    assert notes == []


def test_nested_lists_keep_their_kind():
    text, _, _ = markdown(item("eins", 0, 5) + item("a", 1, 5) + item("b", 1, 5) + item("zwei", 0, 5) + paragraph(run("Ende")))
    lines = [line for line in text.split("\n") if line.strip()]
    assert [line.strip() for line in lines] == ["- eins", "1. a", "2. b", "- zwei", "Ende"]
    assert lines[1].startswith("  ")


def test_a_table():
    row = "<w:tr>{}</w:tr>"
    cell = "<w:tc>{}</w:tc>"
    text, _, _ = markdown(
        "<w:tbl>" + row.format(cell.format(paragraph(run("A"))) + cell.format(paragraph(run("B"))))
        + row.format(cell.format(paragraph(run("1"))) + cell.format(paragraph(run("2")))) + "</w:tbl>"
    )
    assert "| A | B |" in text and "| 1 | 2 |" in text


def test_pictures_and_what_stays_behind():
    drawing = '<w:r><w:drawing><wp:docPr descr="Ein Bild"/><a:blip r:embed="r2"/></w:drawing></w:r>'
    text, files, notes = markdown(paragraph(drawing) + paragraph(run("x") + "<w:r><w:footnoteReference/></w:r>"), title="Aus Word")
    assert text.startswith("# Aus Word\n")
    assert "![Ein Bild](Mein%20Text/image1.png)" in text
    assert files["Ordner/Mein Text/image1.png"] == PNG
    assert notes == ["Ordner/Mein Text.docx: not taken over: footnotes"]


def test_a_doctype_is_refused():
    files, notes = import_word.convert({"a.docx": docx(paragraph(run("x")), prefix="<!DOCTYPE x>")})
    assert files == {} and "DOCTYPE" in notes[0]


@pytest.fixture
def no_site(monkeypatch):
    monkeypatch.setattr(importer.projects_store, "slug_taken", lambda *a, **k: False)


def test_a_document_uploaded_as_it_is(no_site):
    drawing = '<w:r><w:drawing><wp:docPr descr=""/><a:blip r:embed="r2"/></w:drawing></w:r>'
    plan = importer.plan(docx(paragraph(run("Handbuch"), HEADING) + paragraph(drawing)), new_project_name="Neu")
    assert plan.tool == "word"
    [page] = plan.categories[0].pages
    assert page.title == "Handbuch"
    assert "](../assets/imported/document/image1.png)" in page.body
    assert list(plan.assets.values()) == ["imported/document/image1.png"]


def test_a_missed_file_is_named_with_its_kind_and_its_page(no_site):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("docs/a.md", "# Seite A\n\n[Vertrag](files/vertrag.pdf)\n")
        archive.writestr("docs/files/vertrag.pdf", b"%PDF")
        archive.writestr("docs/Andere.txt", b"x")
    plan = importer.plan(buffer.getvalue(), new_project_name="Neu")
    assert plan.skipped[0]["path"].endswith("files/vertrag.pdf")
    assert "PDF" in plan.skipped[0]["reason"] and plan.skipped[0]["used_on"] == ["Seite A"]
    assert "used_on" not in plan.skipped[1]
    assert any("links to a file that is not imported" in w["message"] for w in plan.warnings)
