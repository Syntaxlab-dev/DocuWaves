import { useEffect, useMemo, useRef, useState, type CSSProperties, type HTMLAttributes, type ReactNode } from "react";
import { AlertOctagon, AlertTriangle, Info, Lightbulb, MessageSquareWarning, WrapText, type LucideIcon } from "lucide-react";
import ReactMarkdown, { defaultUrlTransform, type Components } from "react-markdown";
import remarkGfm from "remark-gfm";
import remarkMath from "remark-math";
import type { Pluggable } from "unified";
import type { Element, ElementContent } from "hast";
import { Checklist, ChecklistItem, TaskCheckbox } from "@/components/blocks/Checklist";
import { Compare } from "@/components/blocks/Compare";
import { CsvTable } from "@/components/blocks/CsvTable";
import { DataChart } from "@/components/blocks/DataChart";
import { Fold } from "@/components/blocks/Fold";
import { OwnValuesForm } from "@/components/blocks/OwnValues";
import { Video } from "@/components/blocks/Video";
import { CopyButton } from "@/components/CopyButton";
import { GlossaryTerm } from "@/components/GlossaryTerm";
import { MermaidDiagram } from "@/components/MermaidDiagram";
import { OpenApiReference } from "@/components/OpenApiReference";
import { SmartTable } from "@/components/SmartTable";
import { Tabs } from "@/components/Tabs";
import { remarkBlockGroups } from "@/lib/blockGroups";
import { remarkBlocks } from "@/lib/blocks";
import { remarkCallouts, type CalloutKind } from "@/lib/callouts";
import { rehypeGlossary, type GlossaryEntry } from "@/lib/glossary";
import { collectHeadings, stripRedundantTitle } from "@/lib/headings";
import { useI18n } from "@/lib/i18n";
import { remarkOwnValues, useOwnValues, type ValueField } from "@/lib/ownValues";
import { setReaderPrefs, useReaderPrefs } from "@/lib/readerPrefs";
import { remarkTabs } from "@/lib/tabs";
import { commandsOf, TERMINAL_LANGUAGES } from "@/lib/terminal";
import { InsideLink, ZoomImage } from "@/components/ZoomImage";
import { PreviewLink } from "@/components/LinkPreview";

/**
 * Images are written in a page as a plain relative path
 * (`![Dashboard](../assets/dashboard.png)`) so the same .md still renders on
 * GitHub -- which means the browser can't load them as-is: relative to
 * /p/<project>/<page> they point at nothing. `projectSlug`, `versionDir` and
 * `categorySlug` are the page's location in the content repo, and are all
 * that's needed to turn such a path into the public asset URL.
 *
 * `versionDir` is the DIRECTORY name of the page's documentation version
 * ("current", "v2.0"), not the URL segment -- "" for an unversioned project,
 * where the path resolved is exactly the one it always was. It matters
 * because assets/ moves under the version with the pages that use it, so
 * v2.0's screenshot and current's are two different files reached by the
 * same `../assets/x.png`.
 *
 * All three are optional: without them (nothing renders MarkdownView that
 * way today, but a future caller might) relative images are simply left
 * alone rather than rewritten into a wrong URL.
 *
 * Heading anchors, code-block copy buttons and Mermaid diagrams need no props
 * at all, so the admin editor's preview pane gets them too without knowing
 * about them.
 */
/**
 * KaTeX and highlight.js are the two largest things a page can need, and most
 * pages need at most one of them, so neither is in the main bundle: each is
 * fetched the first time a page has maths or a fenced code block, then kept.
 * Until it arrives the page is already readable (a formula shows as its
 * source, a code block as plain text) and it re-renders once it has.
 *
 * KaTeX's stylesheet comes with it. Its web fonts are only fetched by the
 * browser when a formula actually renders.
 */
const lazyRehype = {
  // throwOnError false: a malformed formula is shown in red, in place,
  // rather than taking down the whole page render. An author's typo must
  // never cost the reader the rest of the document.
  katex: {
    plugin: null as Pluggable | null,
    loading: null as Promise<Pluggable> | null,
    load: () =>
      Promise.all([import("rehype-katex"), import("katex/dist/katex.min.css")]).then(
        ([module]): Pluggable => [module.default, { throwOnError: false }],
      ),
  },
  // plainText: "mermaid" is not a highlight.js language, it's a diagram.
  // Told plainly, the highlighter leaves the block completely alone -- no
  // `hljs` class, no spans -- which keeps its source in one piece for
  // MermaidDiagram and makes the fallback shown when a diagram doesn't parse
  // look like the plain block it is. Without it rehype-highlight instead
  // emits a "not registered" warning per block, per render pass.
  highlight: {
    plugin: null as Pluggable | null,
    loading: null as Promise<Pluggable> | null,
    load: () => import("rehype-highlight").then((module): Pluggable => [module.default, { plainText: ["mermaid", "openapi", "chart", "csv", "terminal"] }]),
  },
};

function useLazyRehype(name: keyof typeof lazyRehype, needed: boolean): Pluggable | null {
  const entry = lazyRehype[name];
  const [plugin, setPlugin] = useState<Pluggable | null>(entry.plugin);
  useEffect(() => {
    if (!needed || plugin) return;
    let alive = true;
    entry.loading ??= entry.load().then((loaded) => (entry.plugin = loaded));
    entry.loading.then(
      (loaded) => alive && setPlugin(loaded),
      () => {
        // Offline, or a deploy replaced the chunk: the page stays readable
        // without it, and the next page tries again.
        entry.loading = null;
      },
    );
    return () => {
      alive = false;
    };
  }, [entry, needed, plugin]);
  return needed ? plugin : null;
}

export function MarkdownView({
  content,
  projectSlug,
  categorySlug,
  versionDir,
  title,
  lang,
  glossary,
  imageSizes,
}: {
  content: string;
  /** Width and height of the page's images, by the path as written: the
   *  browser keeps their place free, and the text does not jump. */
  imageSizes?: Record<string, [number, number]>;
  /** The project's glossary: the first use of each term gets a tooltip. */
  glossary?: GlossaryEntry[];
  projectSlug?: string;
  categorySlug?: string;
  versionDir?: string;
  /** The language this Markdown is written in, when it is NOT the document's
   *  own -- which happens on a page that has no translation yet and is
   *  served in another language (see PublicPage). Everything around the text
   *  is in the reader's language and <html lang> says so; this is what says
   *  the text itself isn't, which is what a screen reader pronounces from
   *  and what a browser offers to translate. Undefined the rest of the time,
   *  so the element carries no lang at all and inherits, exactly as before. */
  lang?: string;
  /** The page's own title, already shown above the body. When the Markdown
   *  opens by repeating it as an `# H1`, that copy is dropped -- see
   *  stripRedundantTitle(). */
  title?: string;
}) {
  const { t } = useI18n();

  // Writing `# Installation` at the top of a page whose title is already
  // "Installation" is the normal thing to do -- it is what every Markdown
  // file outside this CMS looks like, it is what a pasted README looks
  // like, and it is how the file reads on GitHub, where nothing prints the
  // frontmatter title. So the duplicate is dropped here rather than being
  // something authors have to know about and remove by hand.
  const body = useMemo(() => stripRedundantTitle(content, title), [content, title]);

  // Keyed by source line, see lib/headings.ts for why that and not a
  // render-order counter.
  const headingIds = useMemo(() => {
    const byLine = new Map<number, string>();
    for (const heading of collectHeadings(body, 4)) byLine.set(heading.line, heading.id);
    return byLine;
  }, [body]);

  const katex = useLazyRehype("katex", body.includes("$"));
  const highlight = useLazyRehype("highlight", body.includes("```") || body.includes("~~~"));
  // The glossary runs first, on the text as written -- before highlighting
  // turns code into spans it must not look inside anyway.
  const glossaryPlugin = useMemo(() => (glossary?.length ? rehypeGlossary(glossary) : null), [glossary]);
  const rehypePlugins = useMemo(
    () => [glossaryPlugin, highlight, katex].filter((p): p is Pluggable => p !== null),
    [glossaryPlugin, highlight, katex],
  );

  const ownValues = useOwnValues();
  // remark-math finds $inline$ and $$display$$; rehype-katex turns
  // what it found into markup. KaTeX rather than MathJax: it renders
  // synchronously, in one pass, with no layout reflow afterwards --
  // which matters because these pages are also printed.
  // remarkCallouts: GitHub's `> [!WARNING]` boxes, see lib/callouts.ts.
  // remarkTabs: `<!-- tabs -->` groups, see lib/tabs.ts.
  // remarkBlockGroups: folding text and columns, see lib/blockGroups.ts.
  // remarkBlocks: steps, cards, badges and the like, see lib/blocks.ts.
  // remarkOwnValues: the reader's own domain in the examples.
  const remarkPlugins = useMemo(
    (): Pluggable[] => [remarkGfm, remarkMath, remarkTabs, remarkBlockGroups, remarkCallouts, remarkBlocks, remarkOwnValues(ownValues)],
    [ownValues],
  );

  // Kept from render to render: with a new function for every element each
  // time, React would take every table, tab and field in the page for a new
  // one, and what a reader sorted, opened or is typing into would be gone.
  const components = useMemo(
    (): Components => ({
      // `node` is react-markdown's own hast node -- destructured out
      // (and never used) purely so the spread below doesn't put it on
      // the DOM element, which React would warn about.
      img({ node, src, alt, ...props }) {
        void node;
        const raw = typeof src === "string" ? src : "";
        const resolved = resolveImageSrc(raw, projectSlug, categorySlug, versionDir);

        // A video or audio file written with image syntax -- `![A short
        // tour](../assets/tour.mp4)`. Markdown has no element of its own
        // for media, and the alternative would be raw HTML in pages,
        // which means turning on rehype-raw and accepting arbitrary
        // markup from the content repo. This asks for no new syntax an
        // author has to learn, and renders as a plain link anywhere else
        // the file is read.
        const kind = mediaKind(raw);
        if (kind && resolved) {
          const Tag = kind;
          return (
            <Tag
              src={resolved}
              controls
              preload="metadata"
              className="my-4 w-full rounded-lg"
              // The alt text is the only description there is, so it
              // becomes the accessible name rather than being dropped.
              aria-label={alt || undefined}
            >
              {/* Shown by browsers that cannot play the format at all. */}
              <a href={resolved}>{alt || resolved}</a>
            </Tag>
          );
        }

        const image = (
          <ZoomImage
            {...props}
            // undefined, never "": a src of "" makes the browser
            // re-request the current page as an image. Empty is what
            // urlTransform returns for a protocol it refuses.
            src={resolved || undefined}
            alt={alt ?? ""}
            width={imageSizes?.[raw]?.[0]}
            height={imageSizes?.[raw]?.[1]}
            loading="lazy"
            decoding="async"
          />
        );
        // `![Alt](x.png "Caption")`: the title becomes a visible caption
        // under the image. Spans, not <figure>: the image sits inside a
        // paragraph, where a figure is not allowed.
        if (typeof props.title === "string" && props.title.trim()) {
          return (
            <span className="image-figure">
              {image}
              <span className="image-caption">{props.title}</span>
            </span>
          );
        }
        return image;
      },
      // Wide tables scroll sideways in place on a phone instead of
      // widening the page (index.css .table-wrap).
      table({ node, children }) {
        return <SmartTable rows={cellTexts(node)}>{children}</SmartTable>;
      },
      a({ node, children, ...props }) {
        void node;
        return (
          <InsideLink.Provider value={true}>
            <PreviewLink {...props}>{children}</PreviewLink>
          </InsideLink.Provider>
        );
      },
      h2({ node, children, ...props }) {
        return (
          <Heading tag="h2" id={headingIds.get(node?.position?.start.line ?? -1)} label={t("page.headingAnchor")} {...props}>
            {children}
          </Heading>
        );
      },
      h3({ node, children, ...props }) {
        return (
          <Heading tag="h3" id={headingIds.get(node?.position?.start.line ?? -1)} label={t("page.headingAnchor")} {...props}>
            {children}
          </Heading>
        );
      },
      h4({ node, children, ...props }) {
        return (
          <Heading tag="h4" id={headingIds.get(node?.position?.start.line ?? -1)} label={t("page.headingAnchor")} {...props}>
            {children}
          </Heading>
        );
      },
      details({ node, children, ...props }) {
        void node;
        return <Fold {...props}>{children}</Fold>;
      },
      input({ node, ...props }) {
        void node;
        return <TaskCheckbox {...props} />;
      },
      li({ node, children, ...props }) {
        const className = node?.properties?.className;
        const item = <li {...props}>{children}</li>;
        if (!node || !Array.isArray(className) || !className.includes("task-list-item")) return item;
        return <ChecklistItem.Provider value={taskText(node)}>{item}</ChecklistItem.Provider>;
      },
      pre({ node, children, ...props }) {
        // A ```mermaid block is a picture, not code -- everything else
        // stays the fenced block it always was.
        const diagram = fencedSource(node, "mermaid");
        if (diagram !== null) return <MermaidDiagram code={diagram} />;
        // A ```openapi block is an API reference, see OpenApiReference.
        const spec = fencedSource(node, "openapi");
        if (spec !== null) return <OpenApiReference source={spec} />;
        const { title, language, lineNumbers, marked, added, removed, lines, words } = codeInfo(node);
        const source = language === "csv" || language === "chart" ? (fencedSource(node, language) ?? "") : "";
        if (language === "csv" && words.includes("table")) return <CsvTable source={source} title={title} />;
        if (language === "chart") {
          return <DataChart source={source} kind={words.includes("line") ? "line" : "bar"} title={title} />;
        }
        return (
          <CodeBlock
            title={title}
            language={language}
            lineNumbers={lineNumbers}
            marked={marked}
            added={added}
            removed={removed}
            lines={lines}
            {...props}
          >
            {children}
          </CodeBlock>
        );
      },
      div({ node, children, ...props }) {
        if (node?.properties?.dataTabs !== undefined) {
          const labels = (node.children ?? [])
            .filter((child): child is Element => child.type === "element")
            .map((panel) => String(panel.properties?.dataTabLabel ?? ""));
          return <Tabs labels={labels}>{children}</Tabs>;
        }
        // A panel: Tabs wraps it in the element that does the showing
        // and hiding, so it adds no box of its own.
        if (node?.properties?.dataTabLabel !== undefined) return <>{children}</>;
        if (node?.properties?.dataCompare !== undefined) return <Compare>{children}</Compare>;
        if (typeof node?.properties?.dataValues === "string") {
          return <OwnValuesForm fields={JSON.parse(node.properties.dataValues) as ValueField[]} />;
        }
        if (node?.properties?.dataChecklist !== undefined) return <Checklist>{children}</Checklist>;
        if (node?.properties?.dataVideo !== undefined) {
          return (
            <Video url={String(node.properties.dataVideo)} title={String(node.properties.dataVideoTitle ?? "")}>
              {children}
            </Video>
          );
        }
        return <div {...props}>{children}</div>;
      },
      span({ node, children, ...props }) {
        const index = node?.properties?.dataGlossary;
        const entry = index !== undefined && glossary ? glossary[Number(index)] : undefined;
        if (!entry) return <span {...props}>{children}</span>;
        return (
          <GlossaryTerm term={entry.term} definition={entry.definition}>
            {children}
          </GlossaryTerm>
        );
      },
      blockquote({ node, children, ...props }) {
        const kind = node?.properties?.dataCallout as CalloutKind | undefined;
        if (!kind) return <blockquote {...props}>{children}</blockquote>;
        const { icon: Icon, label } = CALLOUTS[kind];
        const own = node?.properties?.dataCalloutTitle;
        const heading = (
          <>
            <Icon className="h-4 w-4" aria-hidden="true" />
            {/* The kind is only a colour and an icon once the box has a
                title of its own: said in words for whoever sees neither. */}
            {own ? <span className="sr-only">{t(label)}: </span> : null}
            {own ? String(own) : t(label)}
          </>
        );
        const fold = node?.properties?.dataCalloutFold;
        if (fold) {
          return (
            <details className={`callout callout-${kind}`} open={fold === "open"}>
              <summary className="callout-title">{heading}</summary>
              {children}
            </details>
          );
        }
        return (
          <div className={`callout callout-${kind}`} role="note">
            <p className="callout-title">{heading}</p>
            {children}
          </div>
        );
      },
    }),
    [t, headingIds, glossary, projectSlug, categorySlug, versionDir, imageSizes],
  );

  return (
    <div className="markdown-body" lang={lang}>
      <ReactMarkdown
        remarkPlugins={remarkPlugins}
        // Highlighting and KaTeX: see lazyRehype above.
        rehypePlugins={rehypePlugins}
        urlTransform={urlTransform}
        components={components}
      >
        {body}
      </ReactMarkdown>
    </div>
  );
}

/** A heading with no id is one collectHeadings() didn't pick up (a setext
 *  heading, say) -- rendered plain rather than given an ad-hoc id, since
 *  nothing in the contents links to it and an invented id would be the one
 *  thing that could still drift. */
function Heading({
  tag: Tag,
  id,
  label,
  children,
  ...props
}: { tag: "h2" | "h3" | "h4"; id?: string; label: string; children?: ReactNode } & HTMLAttributes<HTMLHeadingElement>) {
  if (!id) return <Tag {...props}>{children}</Tag>;
  return (
    <Tag {...props} id={id}>
      {children}
      <a href={`#${id}`} className="heading-anchor" aria-label={label}>
        #
      </a>
    </Tag>
  );
}

const CALLOUTS = {
  note: { icon: Info, label: "callout.note" },
  tip: { icon: Lightbulb, label: "callout.tip" },
  important: { icon: MessageSquareWarning, label: "callout.important" },
  warning: { icon: AlertTriangle, label: "callout.warning" },
  caution: { icon: AlertOctagon, label: "callout.caution" },
} as const satisfies Record<CalloutKind, { icon: LucideIcon; label: string }>;

/**
 * What the fence line says about a block beyond its language:
 *
 *     ```python title="app/main.py" {2,5-7} showLineNumbers
 *
 * The part after the language is the fence's "meta" string, which Markdown
 * itself ignores and remark hands through on the <code> element. Read here:
 * `title`, `{…}` (lines to highlight, the notation other docs tools use
 * too), `ins={…}` and `del={…}` (lines added and removed) and
 * `showLineNumbers`. `words` is what is left, for the blocks that read more
 * (`csv table`, `chart line`). Anything else is left alone, so a meta string
 * written for another tool does no harm here.
 */
export function parseCodeMeta(meta: string): {
  title: string;
  lineNumbers: boolean;
  marked: Set<number>;
  added: Set<number>;
  removed: Set<number>;
  words: string[];
} {
  const title = /(?:^|\s)title=(?:"([^"]*)"|'([^']*)'|(\S+))/.exec(meta);
  // Outside the title's quotes, so a file called "a{1}.txt" marks nothing.
  const rest = title ? meta.replace(title[0], " ") : meta;
  return {
    title: title ? (title[1] ?? title[2] ?? title[3] ?? "").trim() : "",
    lineNumbers: /(?:^|\s)(?:showLineNumbers|lineNumbers|linenums)(?:\s|$)/.test(rest),
    marked: lineSet(/(?:^|\s)\{([\d\s,-]+)\}/.exec(rest)?.[1]),
    added: lineSet(/(?:^|\s)ins=\{([\d\s,-]+)\}/.exec(rest)?.[1]),
    removed: lineSet(/(?:^|\s)del=\{([\d\s,-]+)\}/.exec(rest)?.[1]),
    words: rest.toLowerCase().split(/\s+/).filter(Boolean),
  };
}

/** The lines "2,5-7" names. */
function lineSet(ranges = ""): Set<number> {
  const lines = new Set<number>();
  for (const part of ranges.split(",")) {
    const [from, to] = part.split("-").map((n) => parseInt(n.trim(), 10));
    if (!Number.isFinite(from)) continue;
    const end = Number.isFinite(to) ? Math.min(to, from + 500) : from;
    for (let line = from; line <= end; line++) if (line > 0) lines.add(line);
  }
  return lines;
}

/** The text of a table's body, row by row and cell by cell. */
function cellTexts(table?: Element): string[][] {
  const inside = (parent: Element | undefined, ...tags: string[]) =>
    (parent?.children ?? []).filter((c): c is Element => c.type === "element" && tags.includes(c.tagName));
  return inside(inside(table, "tbody")[0], "tr").map((row) => inside(row, "td", "th").map((cell) => textOf(cell).trim()));
}

/** A task's own words, without the tasks nested under it. */
function taskText(item: Element): string {
  return item.children
    .filter((child) => !(child.type === "element" && (child.tagName === "ul" || child.tagName === "ol")))
    .map((child) => textOf(child as ElementContent))
    .join("")
    .trim();
}

function textOf(node: ElementContent | Element): string {
  if (node.type === "text") return node.value;
  if (node.type === "element") return node.children.map((c) => textOf(c as ElementContent)).join("");
  return "";
}

function codeInfo(node?: Element): ReturnType<typeof parseCodeMeta> & { language: string; lines: number } {
  const code = node?.children.find((child) => child.type === "element");
  if (code?.type !== "element" || code.tagName !== "code")
    return { ...parseCodeMeta(""), language: "", lines: 0 };
  const meta = typeof code.data === "object" && code.data && "meta" in code.data ? String(code.data.meta ?? "") : "";
  const className = code.properties?.className;
  const languageClass = Array.isArray(className)
    ? className.map(String).find((name) => name.startsWith("language-"))
    : undefined;
  return {
    ...parseCodeMeta(meta),
    language: languageClass ? languageClass.slice("language-".length) : "",
    lines: textOf(code).replace(/\n$/, "").split("\n").length,
  };
}

function CodeBlock({
  children,
  title,
  language,
  lineNumbers = false,
  marked,
  added,
  removed,
  lines = 0,
  ...props
}: HTMLAttributes<HTMLPreElement> & {
  title?: string;
  language?: string;
  lineNumbers?: boolean;
  marked?: Set<number>;
  added?: Set<number>;
  removed?: Set<number>;
  lines?: number;
}) {
  const preRef = useRef<HTMLPreElement>(null);
  const marks = [
    ...[...(marked ?? [])].map((line) => ({ line, kind: "" })),
    ...[...(added ?? [])].map((line) => ({ line, kind: " is-added" })),
    ...[...(removed ?? [])].map((line) => ({ line, kind: " is-removed" })),
  ].filter(({ line }) => line <= lines);
  const terminal = TERMINAL_LANGUAGES.has(language ?? "");
  const { t } = useI18n();
  const { wrap } = useReaderPrefs();
  const [tooWide, setTooWide] = useState(false);
  useEffect(() => {
    const pre = preRef.current;
    if (!pre || typeof ResizeObserver === "undefined") return;
    // Only while lines run on: once they wrap, nothing is too wide any more.
    const observer = new ResizeObserver(() => setTooWide(pre.scrollWidth > pre.clientWidth + 1));
    observer.observe(pre);
    return () => observer.disconnect();
  }, []);

  return (
    <div className={`code-block${title ? " has-title" : ""}${terminal ? " is-terminal" : ""}`}>
      {/* A file name says where this code goes, which is the question a
          reader copying it has first. The language is only shown next to a
          title: on its own the highlighting already says it. */}
      {title && (
        <div className="code-title">
          <span className="truncate">{title}</span>
          {language && <span className="code-language">{language}</span>}
        </div>
      )}
      {/* Line numbers and marked lines lie over the block rather than in
          it: the highlighter's spans cross line ends, and cutting them up
          per line is far more machinery than a gutter needs. They line up
          because a <pre> never wraps (in print, where it does, they are
          left out). Copying takes the <pre>'s text, so neither is copied. */}
      <div className={`code-body${lineNumbers ? " has-numbers" : ""}`}>
        {marks.map(({ line, kind }) => (
          <span key={line + kind} className={`code-mark${kind}`} style={{ "--line": line - 1 } as CSSProperties} aria-hidden="true" />
        ))}
        {lineNumbers && (
          <span className="code-gutter" aria-hidden="true">
            {Array.from({ length: lines }, (_, i) => (
              <span key={i} className={marked?.has(i + 1) ? "is-marked" : undefined}>
                {i + 1}
              </span>
            ))}
          </span>
        )}
        {/* What scrolls has to be reachable by keyboard to be scrolled. */}
        <pre ref={preRef} {...props} tabIndex={tooWide && !wrap ? 0 : undefined}>
          {children}
        </pre>
      </div>
      {/* textContent of the rendered <pre>, not the Markdown source: by this
          point rehype-highlight has split the code into nested <span>s, and
          the DOM is where the block's plain text still exists in one piece. */}
      {(tooWide || wrap) && (
        <button
          type="button"
          className="code-copy code-wrap"
          data-state="idle"
          aria-pressed={wrap}
          aria-label={t("reader.wrap")}
          title={t("reader.wrap")}
          onClick={() => setReaderPrefs({ wrap: !wrap })}
        >
          <WrapText className="h-3.5 w-3.5" aria-hidden="true" />
        </button>
      )}
      <CopyButton
        getText={() => {
          const text = preRef.current?.textContent ?? "";
          // Pasting what a terminal answered back into one helps nobody.
          return terminal ? commandsOf(text) : text;
        }}
      />
    </div>
  );
}

/**
 * The source of a fenced block in `language` (```mermaid, ```openapi), or
 * null for every other `<pre>`.
 *
 * Read off the hast node rather than out of the rendered React children: by
 * the time `pre` is called those are React elements, and digging the text
 * back out of them would mean knowing how the highlighter nested its spans.
 * The hast node is the Markdown as it was parsed, which is exactly the string
 * mermaid has to be handed -- fence indentation, blank lines and all.
 */
function fencedSource(node: Element | undefined, language: string): string | null {
  const code = node?.children.find((child) => child.type === "element");
  if (code?.type !== "element" || code.tagName !== "code") return null;
  const className = code.properties?.className;
  if (!Array.isArray(className) || !className.includes(`language-${language}`)) return null;
  return nodeText(code);
}

/** All the text under a hast node, in order. Recursive rather than reading
 *  the one child a fenced block normally has: nothing then depends on
 *  whatever the rehype plugins ahead of this did or didn't wrap it in. */
function nodeText(node: ElementContent): string {
  if (node.type === "text") return node.value;
  if (node.type === "element") return node.children.map(nodeText).join("");
  return "";
}

/**
 * react-markdown's own URL sanitizer allows http/https/mailto/tel and
 * nothing else, which also strips a `data:` image -- a perfectly normal way
 * to inline a small diagram in a Markdown file, and harmless in an <img>
 * (an image is a non-scripting context, unlike an <a href>). Widened for
 * exactly that one case; every other URL, and every href anywhere, still
 * goes through the default sanitizer untouched.
 */
const urlTransform = (url: string, key: string, node: { tagName?: string }): string =>
  key === "src" && node.tagName === "img" && /^data:image\//i.test(url) ? url : defaultUrlTransform(url);

/** Anything with its own scheme (http:, https:, data:, blob:), a
 *  protocol-relative `//host/...`, a site-absolute `/foo.png` or a bare
 *  `#anchor` is already a complete address and must survive untouched. */
const ABSOLUTE_SRC = /^([a-z][a-z0-9+.-]*:|\/\/|\/|#)/i;

export function resolveImageSrc(src: string, projectSlug?: string, categorySlug?: string, versionDir?: string): string {
  if (!src || !projectSlug || ABSOLUTE_SRC.test(src)) return src;

  // A query string or fragment is carried over verbatim; only the path part
  // takes part in the ../ resolution below.
  const cut = src.search(/[?#]/);
  const path = cut === -1 ? src : src.slice(0, cut);
  const suffix = cut === -1 ? "" : src.slice(cut);

  // Resolved against the PAGE's directory -- the category directory, one
  // level below the version's when the project has one, since a page is
  // content/<project>/[<version>/]<category>/<page>.md. Popping past the
  // project directory (not past the version's) is what stays "outside your
  // own project", which is also exactly where the server's own containment
  // check draws the line.
  const segments: string[] = [versionDir, categorySlug].filter((part): part is string => Boolean(part));
  for (const part of path.split("/")) {
    if (part === "" || part === ".") continue;
    if (part !== "..") {
      segments.push(part);
      continue;
    }
    // Popping past the project directory means the author pointed at
    // something outside their own project. The server would 404 it anyway;
    // leaving the src untouched makes it visibly broken in the editor
    // preview instead of quietly pointing somewhere unexpected.
    if (segments.length === 0) return src;
    segments.pop();
  }

  // encodeURI, not encodeURIComponent: it escapes a literal space but
  // leaves an already percent-encoded name (`my%20shot.png`, which is how
  // Markdown has to spell one) alone instead of double-encoding it.
  return `/api/public/assets/${encodeURIComponent(projectSlug)}/${encodeURI(segments.join("/"))}${suffix}`;
}

/** `video`, `audio`, or "" for anything that is a still image.
 *
 *  Extensions only, and the same list the server will actually serve (see
 *  content_assets.MEDIA_TYPES). A query string or fragment is ignored, so
 *  `tour.mp4?v=2` still reads as a video. */
function mediaKind(src: string): "video" | "audio" | "" {
  const path = src.split(/[?#]/)[0].toLowerCase();
  if (/\.(mp4|webm|ogv)$/.test(path)) return "video";
  if (/\.(mp3|m4a|oga|wav)$/.test(path)) return "audio";
  return "";
}
