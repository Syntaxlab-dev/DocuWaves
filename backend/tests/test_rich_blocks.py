"""The page's blocks without a browser: in the exports, in search text and
for search engines (services/rich_blocks.py)."""
from xml.etree import ElementTree

import pytest

from app.services import project_export, prose, rich_blocks, static_export


def export(markdown: str) -> str:
    rendered = static_export._renderer().render(markdown)
    return static_export._badges(static_export._callouts(rendered, "en"))


def test_a_marker_gives_the_list_after_it_a_class():
    assert '<ul class="stats">' in export("<!-- stats -->\n\n- **5** things\n")
    assert '<p class="button">' in export("<!-- button -->\n\n[Go](/x)\n")
    # Not what it is for: dropped, and the text stays.
    assert export("<!-- stats -->\n\nText\n") == "<p>Text</p>\n"
    assert export("<!-- something else -->\n\n- a\n").startswith("<ul>")


def test_groups_become_open_details_and_columns():
    html = export("<!-- faq -->\n\n#### A?\n\nYes.\n\n#### B?\n\n- No.\n\n<!-- /faq -->\n\nAfter\n")
    assert html.count('<details open="open"><summary>') == 2 == html.count("</details>")
    assert html.endswith("</div>\n<p>After</p>\n")
    assert '<div class="columns"><div class="column">\n<p>L</p>' in export(
        "<!-- columns -->\n\nL\n\n<!-- column -->\n\nR\n\n<!-- /columns -->\n"
    )


@pytest.mark.parametrize("markdown", [
    "<!-- faq -->\n\n#### Never closed\n",
    "<!-- details -->\n\nNo heading\n\n<!-- /details -->\n",
    "<!-- /columns -->\n\nx\n",
    "<!-- column -->\n",
    "<!-- details -->\n\n### A\n\n<!-- details -->\n\n### B\n\nx\n\n<!-- /details -->\n\n<!-- /details -->\n",
    "<!-- columns -->\n\n- <!-- details -->\n\nR\n\n<!-- /columns -->\n",
])
def test_every_combination_is_well_formed(markdown):
    """An EPUB with one unclosed element does not open at all."""
    ElementTree.fromstring(f"<body>{project_export._xhtml(export(markdown))}</body>")


def test_csv_and_charts_become_tables():
    html = export('```csv table title="A & B"\nx;y\n"1;<2>";3,5\nz\n```\n')
    assert "<caption>A &amp; B</caption>" in html
    assert "<td>1;&lt;2&gt;</td><td>3,5</td>" in html and "<td>z</td><td></td>" in html
    assert "<table>" in export("```chart line\nm,v\nJan,1\n```\n")
    assert '<pre><code class="language-csv">' in export("```csv\na,b\n```\n")


def test_callout_titles_and_inline_words():
    assert "<strong>Mine</strong>\n<p>Body</p>" in export("> [!TIP]- Mine\n> Body\n")
    assert "<strong>Tip</strong>\n<p>Body</p>" in export("> [!TIP]\n> Body\n")
    assert "<kbd>Ctrl</kbd>+<kbd>K</kbd>" in export("`kbd:Ctrl+K`")
    assert "color-swatch" in export("`#3451b2`") and "color-swatch" not in export("`#345`")


def test_search_text_has_the_words_and_not_the_markers():
    text = prose.to_prose(
        "<!-- faq -->\n\n#### Why?\n\n> [!NOTE]- Title\n> `badge:success:New` with `kbd:Ctrl+K`\n\n<!-- /faq -->\n"
    )
    assert text == "Why? Title New with Ctrl+K"


def test_questions_are_read_for_search_engines():
    page = (
        "````markdown\n<!-- faq -->\n\n## Example?\n\nNo.\n\n<!-- /faq -->\n````\n\n"
        "<!-- faq -->\n\n#### One?\n\nFirst.\n\n##### Deeper\n\nMore.\n\n#### Two? ##\n\nSecond.\n\n#### Empty?\n\n<!-- /faq -->\n"
    )
    assert rich_blocks.faq(page) == [("One?", "First.\n\n##### Deeper\n\nMore."), ("Two?", "Second.")]
