import { beforeEach, describe, expect, it } from "vitest";
import { fillIn, remarkOwnValues } from "@/lib/ownValues";
import { remarkBlocks } from "@/lib/blocks";
import { bookmarksFile, importBookmarks, toggleBookmark } from "@/lib/readerHistory";
import { keepPlace, readPlace } from "@/lib/readProgress";
import { pickVoice, sentences, spokenParts } from "@/lib/speech";
import { arrange, nextSort } from "@/lib/tableSort";
import { findPassage, fragmentFor, fragmentForRange, rangeForFragment, textIndex } from "@/lib/textAnchor";
import { blockDiff, markdownBlocks, wordDiff } from "@/lib/textDiff";
import { unified } from "unified";
import remarkParse from "remark-parse";

function dom(html: string): HTMLElement {
  document.body.innerHTML = `<div class="markdown-body">${html}</div>`;
  return document.body.firstElementChild as HTMLElement;
}

describe("links to a passage", () => {
  it("finds again what was marked, across markup and blocks", () => {
    const body = dom("<h2>Setup<a class='heading-anchor'>#</a></h2><p>Run the <b>installer</b> first.</p><p>Then log in.</p>");
    expect(textIndex(body).text).toBe("Setup Run the installer first. Then log in.");
    const range = document.createRange();
    range.setStart(body.querySelector("b")!.firstChild!, 0);
    range.setEnd(body.querySelectorAll("p")[1].firstChild!, 4);
    const hash = fragmentForRange(body, range);
    expect(hash).toBe("#text=installer%20first.%20Then");
    const found = rangeForFragment(body, hash)!;
    expect(found.toString()).toBe("installer first.Then");
  });

  it("tells repeated words apart and shortens long passages", () => {
    const text = "port one, port two, port three";
    expect(fragmentFor(text, 10, 14)).toBe("#text=port&n=2");
    expect(findPassage(text, "#text=port&n=2")).toEqual([10, 14]);
    // The page has lost some of them since: the first is still a good guess.
    expect(findPassage(text, "#text=port&n=9")).toEqual([0, 4]);
    const long = `Start here, ${"word ".repeat(40)}and end there.`;
    const hash = fragmentFor(long, 0, long.length);
    expect(hash.length).toBeLessThan(140);
    expect(findPassage(long, hash)).toEqual([0, long.length]);
  });

  it("ignores what is not a passage or is no longer there", () => {
    for (const hash of ["#setup", "#text=", "#text=%E0%A4%A", "#text=gone"]) expect(findPassage("some text", hash)).toBeNull();
    expect(fragmentFor("a b", 1, 2)).toBe("");
  });
});

describe("own values", () => {
  const fields = [
    { label: "Domain", example: "example.com" },
    { label: "Sub", example: "docs.example.com" },
    { label: "Port", example: "80" },
  ];
  it("replaces whole values in one pass", () => {
    const values = { "docs.example.com": "wiki.80.test", "80": "8443" };
    expect(fillIn("curl https://docs.example.com:80/ # 8080 example.com", fields, values)).toBe(
      "curl https://wiki.80.test:8443/ # 8080 example.com",
    );
    expect(fillIn("$&", [{ label: "", example: "$&" }], { "$&": "$1" })).toBe("$1");
    expect(fillIn("constructor", [{ label: "", example: "constructor" }], {})).toBe("constructor");
  });

  it("reads the marked list and changes only code", () => {
    const markdown = "<!-- values -->\n\n- **Domain:** `a.test`\n- no value\n\nAt a.test: `ping a.test`\n\n```mermaid\na.test\n```\n";
    const processor = unified().use(remarkParse).use(remarkBlocks).use(remarkOwnValues({ "a.test": "b.test" }));
    const tree = JSON.stringify(processor.runSync(processor.parse(markdown)));
    expect(tree).toContain(JSON.stringify(JSON.stringify([{ label: "Domain", example: "a.test" }])));
    expect(tree).toContain("ping b.test");
    expect(tree).toContain('"At a.test: "');
    expect(tree).toContain('"mermaid","meta":null,"value":"a.test"');
  });
});

describe("sorting and filtering a table", () => {
  const rows = [["b10", "2 MB"], ["b9", "1.5 MB"], ["Ä", ""], ["a", "12 MB"]];
  it("compares numbers as numbers and leaves empty cells last", () => {
    expect(arrange(rows, { column: 1, down: false }, "")).toEqual([1, 0, 3, 2]);
    expect(arrange(rows, { column: 1, down: true }, "")).toEqual([3, 0, 1, 2]);
    expect(arrange(rows, { column: 0, down: false }, "", "de")).toEqual([3, 2, 1, 0]);
  });
  it("does not compare different units by their number", () => {
    expect(arrange([["2 GB"], ["10 MB"]], { column: 0, down: false }, "")).toEqual([0, 1]);
  });
  it("filters by every word and goes back to the written order", () => {
    expect(arrange(rows, null, "mb B1")).toEqual([0]);
    let sort = nextSort(null, 1);
    sort = nextSort(sort, 1);
    expect(sort).toEqual({ column: 1, down: true });
    expect(nextSort(sort, 1)).toBeNull();
  });
});

describe("what changed between two versions", () => {
  it("keeps code blocks in one piece", () => {
    expect(markdownBlocks("One\n\n```sh\na\n\nb\n```\n\n\nTwo\n")).toEqual(["One", "```sh\na\n\nb\n```", "Two"]);
  });
  it("pairs a block with its rewording and lists the rest", () => {
    const before = "# A\n\nInstall version 1 first.\n\nGone for good.\n\nEnd";
    const after = "# A\n\nBrand new opening line!\n\nInstall version 2 first.\n\nEnd";
    expect(blockDiff(before, after)).toEqual([
      { kind: "same", blocks: ["# A"] },
      { kind: "added", block: "Brand new opening line!" },
      { kind: "changed", before: "Install version 1 first.", after: "Install version 2 first." },
      { kind: "removed", block: "Gone for good." },
      { kind: "same", blocks: ["End"] },
    ]);
  });
  it("names the changed words", () => {
    expect(wordDiff("Port 80 is open", "Port 443 is open")).toEqual([
      { kind: "same", value: "Port " },
      { kind: "removed", value: "80" },
      { kind: "added", value: "443" },
      { kind: "same", value: " is open" },
    ]);
  });
});

describe("reading aloud", () => {
  it("only uses voices on the device, in the page's language", () => {
    const voice = (lang: string, localService: boolean, isDefault = false) => ({ lang, localService, default: isDefault });
    expect(pickVoice([voice("de-DE", false, true), voice("en-US", true)], "de")).toBeNull();
    expect(pickVoice([voice("de_AT", true), voice("de-DE", true, true)], "de")?.lang).toBe("de-DE");
  });
  it("names code and tables, and reads nested text once", () => {
    const body = dom(
      "<h2>Title<a class='heading-anchor'>#</a></h2><ul><li>One<ul><li>Two</li></ul></li></ul>" +
        "<div class='code-block'><pre>rm -rf</pre><button>Copy</button></div><table><tbody><tr><td><p>x</p></td></tr></tbody></table><div hidden><p>Hidden</p></div>",
    );
    expect(spokenParts(body, { code: "Code.", table: "Table.", figure: "Figure." }).map((p) => p.text)).toEqual([
      "Title", "One", "Two", "Code.", "Table.",
    ]);
  });
  it("cuts long text at sentences", () => {
    expect(sentences("One. Two. Three.", 9)).toEqual(["One. Two.", "Three."]);
    expect(sentences("aaaa bbbb cccc", 9)).toEqual(["aaaa bbbb", "cccc"]);
  });
});

describe("what a browser remembers", () => {
  beforeEach(() => localStorage.clear());
  it("a place in the middle of a page, not its beginning or end", () => {
    keepPlace("/a", { ratio: 0.5, id: "x", title: "X" });
    keepPlace("/b", { ratio: 0.05, id: "", title: "" });
    expect([readPlace("/a")?.id, readPlace("/b")]).toEqual(["x", null]);
    keepPlace("/a", { ratio: 0.99, id: "z", title: "Z" });
    expect(readPlace("/a")).toBeNull();
  });
  it("bookmarks go to another browser, and only addresses of this site come in", () => {
    toggleBookmark({ path: "/p/a", title: "A", context: "" });
    const file = bookmarksFile([
      { path: "/p/a", title: "A", context: "", at: 1 },
      { path: "/p/b", title: "B", context: "P", at: 2 },
      { path: "//evil.test", title: "E", context: "", at: 3 },
      { path: "javascript:alert(1)", title: "J", context: "", at: 4 },
    ]);
    expect(importBookmarks(file)).toBe(1);
    expect(importBookmarks(file)).toBe(0);
    expect([importBookmarks("{"), importBookmarks("null"), importBookmarks("[]")]).toEqual([null, null, null]);
  });
});
