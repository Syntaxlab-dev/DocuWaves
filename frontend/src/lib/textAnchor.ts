/**
 * A link to one marked passage: `#text=first words,last words&n=2`.
 *
 * Browsers have their own notation for this (`#:~:text=`), and it is not used
 * here on purpose: they look for the passage while the document loads, and in
 * this app the text arrives after that. Ours is looked up once the page is on
 * screen, works in every browser, and marks the passage the same way.
 *
 * Both directions read the page through textIndex(), so what was marked and
 * what is looked for are the same characters.
 */
export interface TextIndex {
  /** The page's text, every run of white space as one space. */
  text: string;
  /** Where each character of `text` is in the DOM. */
  at: { node: Text; offset: number }[];
}

/** Interface, not text: the "#" behind a heading, copy buttons, line numbers. */
const CHROME = "button, .heading-anchor, .code-gutter, .code-title, .tabs-print-label, .sr-only, [aria-hidden=true], script, style";
const BLOCK = "p, li, h1, h2, h3, h4, h5, h6, pre, td, th, dt, dd, blockquote, summary, figcaption, div";
/** A passage longer than this is named by how it starts and how it ends. */
const LONG = 80;
const EDGE = 40;

export function textIndex(root: HTMLElement): TextIndex {
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {
    acceptNode: (node) => (node.parentElement?.closest(CHROME) ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT),
  });
  let text = "";
  const at: TextIndex["at"] = [];
  let block: Element | null = null;
  for (let node = walker.nextNode() as Text | null; node; node = walker.nextNode() as Text | null) {
    const here = node.parentElement?.closest(BLOCK) ?? null;
    // Two paragraphs are two words apart, whatever the markup between them.
    if (here !== block && text && !text.endsWith(" ")) {
      text += " ";
      at.push({ node, offset: 0 });
    }
    block = here;
    for (let i = 0; i < node.data.length; i += 1) {
      const c = node.data[i];
      if (/\s/.test(c)) {
        if (!text || text.endsWith(" ")) continue;
        text += " ";
      } else text += c;
      at.push({ node, offset: i });
    }
  }
  return { text, at };
}

/** Whole words from the start (or the end) of a text, up to `EDGE` long. */
function edge(text: string, end: boolean): string {
  if (text.length <= EDGE) return text;
  const part = end ? text.slice(-EDGE) : text.slice(0, EDGE);
  const cut = end ? part.replace(/^\S*\s/, "") : part.replace(/\s\S*$/, "");
  return (cut || part).trim();
}

function occurrences(text: string, needle: string): number[] {
  const found: number[] = [];
  for (let i = text.indexOf(needle); i !== -1; i = text.indexOf(needle, i + 1)) found.push(i);
  return found;
}

/** The fragment for text[from, to). "" for nothing worth linking to. */
export function fragmentFor(text: string, from: number, to: number): string {
  while (from < to && text[from] === " ") from += 1;
  while (to > from && text[to - 1] === " ") to -= 1;
  const passage = text.slice(from, to);
  if (passage.length < 2) return "";
  const long = passage.length > LONG;
  const start = long ? edge(passage, false) : passage;
  const n = occurrences(text, start).indexOf(from) + 1;
  const quote = (s: string) => encodeURIComponent(s).replace(/[(),]/g, (c) => `%${c.charCodeAt(0).toString(16).toUpperCase()}`);
  return `#text=${quote(start)}${long ? `,${quote(edge(passage, true))}` : ""}${n > 1 ? `&n=${n}` : ""}`;
}

/** Where the passage a fragment names is in `text`, or null. */
export function findPassage(text: string, hash: string): [number, number] | null {
  const match = /^#text=([^,&]+)(?:,([^,&]+))?(?:&n=(\d+))?$/.exec(hash);
  if (!match) return null;
  let start: string;
  let end: string;
  try {
    start = decodeURIComponent(match[1]);
    end = match[2] ? decodeURIComponent(match[2]) : "";
  } catch {
    return null;
  }
  const places = occurrences(text, start);
  if (!places.length) return null;
  // Fewer than there were: the page changed, and the first is still the
  // likeliest to be meant.
  const from = places[Number(match[3] ?? 1) - 1] ?? places[0];
  if (!end) return [from, from + start.length];
  const last = text.indexOf(end, from);
  return [from, last === -1 ? from + start.length : last + end.length];
}

/** The marked part of the page as an address, "" when nothing in it is marked. */
export function fragmentForRange(root: HTMLElement, range: Range): string {
  const { text, at } = textIndex(root);
  const inside = ({ node, offset }: TextIndex["at"][number]) =>
    range.comparePoint(node, offset) === 0 && !(range.endContainer === node && range.endOffset <= offset);
  const from = at.findIndex(inside);
  if (from === -1) return "";
  let to = from;
  while (to < at.length && inside(at[to])) to += 1;
  return fragmentFor(text, from, to);
}

export function rangeForFragment(root: HTMLElement, hash: string): Range | null {
  const { text, at } = textIndex(root);
  const found = findPassage(text, hash);
  if (!found) return null;
  const range = document.createRange();
  const first = at[found[0]];
  const last = at[found[1] - 1];
  range.setStart(first.node, first.offset);
  range.setEnd(last.node, Math.min(last.offset + 1, last.node.length));
  return range;
}
