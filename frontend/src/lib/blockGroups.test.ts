import { describe, expect, it } from "vitest";
import { unified } from "unified";
import remarkParse from "remark-parse";
import remarkRehype from "remark-rehype";
import { remarkBlockGroups } from "@/lib/blockGroups";
import { remarkBlocks } from "@/lib/blocks";
import { remarkCallouts } from "@/lib/callouts";
import { collectHeadings } from "@/lib/headings";

type Hast = { type: string; tagName?: string; value?: string; properties?: Record<string, unknown>; children?: Hast[] };

/** The page as tags with their class, whitespace left out. */
function outline(markdown: string): string {
  const processor = unified().use(remarkParse).use(remarkBlockGroups).use(remarkCallouts).use(remarkBlocks).use(remarkRehype);
  const show = (node: Hast): string => {
    if (node.type === "text") return (node.value ?? "").trim();
    const inside = (node.children ?? []).map(show).filter(Boolean).join(" ");
    if (!node.tagName) return inside;
    const classes = Array.isArray(node.properties?.className) ? `.${node.properties.className.join(".")}` : "";
    return `${node.tagName}${classes}(${inside})`;
  };
  return show(processor.runSync(processor.parse(markdown)) as Hast);
}

describe("folding text and columns", () => {
  it("makes a line that opens of every heading of the first one's level", () => {
    expect(outline("<!-- faq -->\n\n#### A?\n\nYes.\n\n##### Deeper\n\n#### B?\n\nNo.\n\n<!-- /faq -->\n")).toBe(
      "div.folds.folds-faq(details.fold(summary(A?) p(Yes.) h5(Deeper)) details.fold(summary(B?) p(No.)))",
    );
  });

  it("puts what is between the column markers side by side", () => {
    expect(outline("<!-- columns -->\n\nL\n\n<!-- column -->\n\nR\n\n<!-- /columns -->\n")).toBe(
      "div.columns(div.column(p(L)) div.column(p(R)))",
    );
  });

  it("nests, and leaves an unusable group as ordinary text", () => {
    expect(outline("<!-- details -->\n\n## A\n\n<!-- details -->\n\n### B\n\nx\n\n<!-- /details -->\n\n<!-- /details -->\n")).toBe(
      "div.folds.folds-details(details.fold(summary(A) div.folds.folds-details(details.fold(summary(B) p(x)))))",
    );
    expect(outline("<!-- details -->\n\nNo heading.\n\n<!-- /details -->\n")).toBe("p(No heading.)");
    expect(outline("<!-- faq -->\n\n## Never closed\n")).toBe("h2(Never closed)");
  });

  it("keeps the headings of folded text out of the contents", () => {
    const source = "## Real\n\n<!-- faq -->\n\n### Question?\n\n<!-- /faq -->\n\n### Also real\n\n#### Deep\n";
    expect(collectHeadings(source).map((h) => h.text)).toEqual(["Real", "Also real"]);
    expect(collectHeadings(source, 4).map((h) => h.id)).toEqual(["real", "also-real", "deep"]);
  });

  it("does not move an old link when an h4 of the same name comes first", () => {
    expect(collectHeadings("#### Linux\n\n## Linux\n", 4).map((h) => h.id)).toEqual(["linux-2", "linux"]);
  });
});

describe("blocks after a marker", () => {
  it("tells folders from files", () => {
    expect(outline("<!-- files -->\n\n- src\n  - a.py\n- empty/\n- b.md\n")).toBe(
      "ul.files(li.folder(src ul(li.file(a.py))) li.folder(empty/) li.file(b.md))",
    );
  });

  it("splits a term from its explanation", () => {
    expect(outline("<!-- definitions -->\n\n- **Term**: What it is.\n- No term.\n")).toBe(
      "dl.definitions(div(dt(Term) dd(p(What it is.))) div(dd(p(No term.))))",
    );
  });

  it("compares exactly two images and makes buttons of links", () => {
    expect(outline("<!-- compare -->\n\n![a](a.png) ![b](b.png)\n")).toBe("div(img() img())");
    expect(outline("<!-- compare -->\n\n![a](a.png)\n")).toBe("p(img())");
    expect(outline("<!-- button -->\n\n[Go](/x)\n")).toBe("p.buttons(a(Go))");
  });

  it("shows keys and colours", () => {
    expect(outline("`kbd:Ctrl+Shift + K` `kbd:Ctrl++` `kbd:+` `#3451b2` `#123`")).toBe(
      "p(span.keys(kbd(Ctrl) + kbd(Shift) + kbd(K)) span.keys(kbd(Ctrl) + kbd(+)) span.keys(kbd(+)) " +
        "span.color-code(span.color-swatch() code(#3451b2)) code(#123))",
    );
  });
});

describe("callouts with a title", () => {
  const properties = (markdown: string) => {
    const processor = unified().use(remarkParse).use(remarkCallouts);
    const root = processor.runSync(processor.parse(markdown)) as { children: { data?: { hProperties?: object } }[] };
    return root.children[0].data?.hProperties;
  };
  it("reads the title and whether the box folds", () => {
    expect(properties("> [!TIP]- My title\n> Text")).toEqual({ dataCallout: "tip", dataCalloutTitle: "My title", dataCalloutFold: "closed" });
    expect(properties("> [!NOTE]+\n> Text")).toEqual({ dataCallout: "note", dataCalloutFold: "open" });
    expect(properties("> [!NOTE]\n> Text")).toEqual({ dataCallout: "note" });
    expect(properties("> [!NOTE] Use `--force` *now*\n> Text")).toEqual({ dataCallout: "note", dataCalloutTitle: "Use --force now" });
    expect(properties("> [!NOTE]x\n> Text")).toBeUndefined();
  });
});
