import { describe, expect, it } from "vitest";
import { htmlToMarkdown, worthConverting } from "./htmlToMarkdown";

describe("htmlToMarkdown", () => {
  it("keeps headings, emphasis and links", () => {
    expect(
      htmlToMarkdown(
        '<h2><b>Titel</b></h2><p>Ein <b>fettes </b>Wort, <i>schräg</i>, <a href="https://example.com/a(1)">Link</a>.</p>',
      ),
    ).toBe("## Titel\n\nEin **fettes** Wort, *schräg*, [Link](https://example.com/a%281%29).".replace(/%28|%29/g, (c) => (c === "%28" ? "(" : ")")));
  });

  it("reads Google Docs: one wrapper, styles instead of tags, nested lists beside their item", () => {
    const html =
      '<b style="font-weight:normal;" id="docs-internal-guid-1"><p><span style="font-weight:700">Wichtig</span><span style="font-weight:400"> hier</span></p>' +
      "<ul><li><p>eins</p></li><ul><li><p>darunter</p></li></ul><li><p>zwei</p></li></ul></b>";
    expect(htmlToMarkdown(html)).toBe("**Wichtig** hier\n\n- eins\n  - darunter\n- zwei");
  });

  it("reads Word's lists, which are paragraphs", () => {
    const item = (level: number, marker: string, text: string) =>
      `<p class="MsoListParagraph" style="mso-list:l0 level${level} lfo1"><span style="mso-list:Ignore">${marker}<span>&nbsp; </span></span>${text}</p>`;
    expect(htmlToMarkdown(item(1, "·", "eins") + item(2, "a.", "zwei") + "<p>Ende</p>")).toBe("- eins\n    1. zwei\n\nEnde");
  });

  it("makes a table of a table and text of a layout", () => {
    expect(htmlToMarkdown("<table><tr><td>A</td><td>B|C</td></tr><tr><td colspan=2>1</td></tr></table>")).toBe(
      "| A | B\\|C |\n| --- | --- |\n| 1 |  |",
    );
    expect(htmlToMarkdown("<table><tr><td><p>nur Text</p></td></tr></table>")).toBe("nur Text");
  });

  it("numbers lists and indents under the number", () => {
    expect(htmlToMarkdown("<ol start=9><li>a</li><li>b<ul><li>c</li></ul></li></ol>")).toBe("9. a\n10. b\n    - c");
  });

  it("leaves no script and no odd link behind, and keeps characters that mean something", () => {
    expect(htmlToMarkdown('<p>a<script>x</script> <a href="javascript:x">b</a> 2*3 snake_case</p><p>1. kein Punkt</p>')).toBe(
      "a b 2\\*3 snake\\_case\n\n1\\. kein Punkt",
    );
  });
});

describe("worthConverting", () => {
  it("is about structure, not about colours", () => {
    expect(worthConverting("<p>nur Text</p>")).toBe(false);
    expect(worthConverting('<b style="font-weight:normal"><p>nur Text</p></b>')).toBe(false);
    expect(worthConverting("<ul><li>a</li></ul>")).toBe(true);
    expect(worthConverting('<meta name="x" content="vscode"><div><b>const</b> a</div>')).toBe(false);
    expect(worthConverting("<pre><b>const</b> a</pre>")).toBe(false);
  });
});
