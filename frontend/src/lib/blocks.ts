/**
 * Small blocks, written so the page still reads right anywhere else Markdown
 * is shown (GitHub, an editor, the content repo) -- the same rule tabs and
 * callouts follow (lib/tabs.ts, lib/callouts.ts). A comment on a line of its
 * own says how the list or paragraph AFTER it is shown:
 *
 *     <!-- steps -->        a list as numbered steps, joined by a line
 *     <!-- cards -->        a list as a grid of cards; a link in an item makes
 *                           the whole card clickable
 *     <!-- timeline -->     a list as a timeline; bold text first is the date
 *     <!-- stats -->        a list as large numbers; bold text first is the number
 *     <!-- files -->        a nested list as a folder tree
 *     <!-- definitions -->  a list as terms (bold text first) and explanations
 *     <!-- checklist -->    a task list the reader ticks off, remembered in
 *                           their browser
 *     <!-- values -->       a list of example values (bold name, then the value as
 *                           code) as fields; what a reader types replaces the
 *                           value in the page's code, see lib/ownValues.ts
 *     <!-- gallery -->      images in a grid
 *     <!-- compare -->      two images under a slider
 *     <!-- button -->       links as buttons
 *     <!-- video -->        a link to a YouTube, Vimeo or PeerTube video as a
 *                           player that loads on click
 *
 * And inline code that starts with a word and a colon:
 *
 *     `badge:Beta`, `badge:success:New`   a small label, optionally coloured
 *     `kbd:Ctrl+K`                        keys
 *     `#3451b2`                           a colour code shows its colour
 *
 * On GitHub the comments are invisible and what is left is an ordinary list,
 * image or link; a badge shows as the code `badge:Beta`, which still says what
 * it means. A marker not followed by what it is for is simply dropped.
 *
 * Blocks around other blocks (folding text, columns) are in lib/blockGroups.ts.
 */

const LISTS = ["steps", "cards", "timeline", "stats", "files", "definitions", "checklist", "values"] as const;
const PARAGRAPHS = ["compare", "button", "video"] as const;
const MARKER = new RegExp(`^<!--\\s*(${[...LISTS, ...PARAGRAPHS, "gallery"].join("|")})\\s*-->$`, "i");
const BADGE = /^badge:(?:(info|success|warning|danger|neutral):)?(.+)$/i;
const KEYS = /^kbd:(.+)$/i;
const COLOR = /^#(?:[0-9a-f]{6}|[0-9a-f]{8})$/i;

type MdNode = {
  type: string;
  value?: string;
  url?: string;
  children?: MdNode[];
  data?: Record<string, unknown>;
};

export function remarkBlocks() {
  return (tree: MdNode) => {
    walk(tree);
  };
}

function marker(node: MdNode | undefined): string | null {
  if (node?.type !== "html" || typeof node.value !== "string") return null;
  return MARKER.exec(node.value.trim())?.[1].toLowerCase() ?? null;
}

function addClass(node: MdNode, name: string) {
  const data = (node.data ??= {});
  const properties = ((data.hProperties as Record<string, unknown> | undefined) ??= {});
  const existing = Array.isArray(properties.className) ? (properties.className as string[]) : [];
  properties.className = [...existing, name];
}

function first(node: MdNode, type: string): MdNode | null {
  if (node.type === type) return node;
  for (const child of node.children ?? []) {
    const found = first(child, type);
    if (found) return found;
  }
  return null;
}

function text(node: MdNode): string {
  if (typeof node.value === "string") return node.value;
  return (node.children ?? []).map(text).join("");
}

function element(tag: string, properties: Record<string, unknown>, children: MdNode[]): MdNode {
  return { type: "richBlock", data: { hName: tag, hProperties: properties }, children };
}

/** What `next` becomes under this marker: itself with a class, or something
 *  else in its place. Null when the marker is not meant for it. */
function shown(kind: string, next: MdNode): MdNode | null {
  if ((LISTS as readonly string[]).includes(kind) || (kind === "gallery" && next.type === "list")) {
    if (next.type !== "list") return null;
    if (kind === "definitions") return definitions(next);
    if (kind === "values") return values(next);
    addClass(next, kind);
    if (kind === "cards") {
      for (const item of next.children ?? []) {
        addClass(item, "card");
        if (first(item, "link")) addClass(item, "card-linked");
      }
    }
    if (kind === "files") markFolders(next);
    return kind === "checklist" ? element("div", { dataChecklist: "true" }, [next]) : next;
  }
  if (next.type !== "paragraph") return null;
  if (kind === "gallery") {
    addClass(next, "gallery");
    return next;
  }
  if (kind === "button") {
    if (!first(next, "link")) return null;
    addClass(next, "buttons");
    return next;
  }
  if (kind === "compare") {
    const images = (next.children ?? []).filter((child) => child.type === "image");
    return images.length === 2 ? element("div", { dataCompare: "true" }, images) : null;
  }
  const link = first(next, "link");
  return link ? element("div", { dataVideo: link.url ?? "", dataVideoTitle: text(link) }, [next]) : null;
}

/** A folder is what has something in it, or a name that ends in a slash. */
function markFolders(list: MdNode): void {
  for (const item of list.children ?? []) {
    const inside = (item.children ?? []).find((child) => child.type === "list");
    const name = (item.children ?? []).filter((child) => child !== inside).map(text).join("");
    addClass(item, inside || /^\S*\/(\s|$)/.test(name) ? "folder" : "file");
    if (inside) markFolders(inside);
  }
}

function definitions(list: MdNode): MdNode {
  return element(
    "dl",
    { className: ["definitions"] },
    (list.children ?? []).map((item) => {
      const [opening, ...others] = item.children ?? [];
      const [term, ...rest] = opening?.children ?? [];
      if (opening?.type !== "paragraph" || term?.type !== "strong") {
        return element("div", {}, [element("dd", {}, item.children ?? [])]);
      }
      // "**Term**: explanation" -- the colon belongs to the list, not to it.
      if (rest[0]?.type === "text") rest[0] = { ...rest[0], value: (rest[0].value ?? "").replace(/^\s*[:–—-]?\s*/, "") };
      return element("div", {}, [
        element("dt", {}, term.children ?? []),
        element("dd", {}, [...(rest.length ? [{ ...opening, children: rest }] : []), ...others]),
      ]);
    }),
  );
}

/** The fields of a values list. Not in that shape: an ordinary list. */
function values(list: MdNode): MdNode {
  const fields = (list.children ?? []).flatMap((item) => {
    const label = first(item, "strong");
    const example = first(item, "inlineCode")?.value?.trim();
    return label && example ? [{ label: text(label).replace(/:\s*$/, ""), example }] : [];
  });
  return fields.length ? element("div", { dataValues: JSON.stringify(fields) }, [list]) : list;
}

function inline(value: string): MdNode | null {
  const badge = BADGE.exec(value);
  if (badge && badge[2].trim()) {
    return {
      type: "badge",
      data: { hName: "span", hProperties: { className: ["badge", `badge-${(badge[1] ?? "info").toLowerCase()}`] } },
      children: [{ type: "text", value: badge[2].trim() }],
    };
  }
  const keys = KEYS.exec(value)?.[1].trim();
  if (keys) {
    // A plus between two keys joins them; one at the end is the key itself.
    const names = keys.split(/(?<=[^+\s])\s*\+\s*(?=.)/).filter(Boolean);
    const children = names.flatMap((name, i): MdNode[] => [
      ...(i ? [{ type: "text", value: "+" }] : []),
      element("kbd", {}, [{ type: "text", value: name }]),
    ]);
    return element("span", { className: ["keys"] }, children);
  }
  if (COLOR.test(value)) {
    return element("span", { className: ["color-code"] }, [
      element("span", { className: ["color-swatch"], style: `background:${value}`, ariaHidden: "true" }, []),
      element("code", {}, [{ type: "text", value }]),
    ]);
  }
  return null;
}

function walk(node: MdNode): void {
  const children = node.children;
  if (!children) return;
  for (let i = 0; i < children.length; i += 1) {
    const child = children[i];
    const kind = marker(child);
    if (kind) {
      const replacement = children[i + 1] ? shown(kind, children[i + 1]) : null;
      if (replacement) children[i + 1] = replacement;
      children.splice(i, 1);
      i -= 1;
      continue;
    }
    if (child.type === "inlineCode" && typeof child.value === "string") {
      const replacement = inline(child.value.trim());
      if (replacement) children[i] = replacement;
      continue;
    }
    walk(child);
  }
}
