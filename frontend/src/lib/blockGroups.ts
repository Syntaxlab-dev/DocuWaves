/**
 * Blocks that hold other blocks, between an opening and a closing marker --
 * the same shape tabs have (lib/tabs.ts), and for the same reason: on GitHub
 * the comments are invisible and what is left are headings with their text.
 *
 * DETAILS: every heading of the first one's level becomes a line that opens
 * and closes the text under it. FAQ is the same for questions; the server
 * also tells search engines about them (backend services/rich_blocks.py).
 *
 *     <!-- faq -->
 *
 *     #### Does it need a database?
 *
 *     No. SQLite is built in.
 *
 *     <!-- /faq -->
 *
 * COLUMNS: two or three texts next to each other, one below the other on a
 * phone, with `<!-- column -->` between them.
 *
 *     <!-- columns -->
 *
 *     Left.
 *
 *     <!-- column -->
 *
 *     Right.
 *
 *     <!-- /columns -->
 *
 * A group that is never closed, or a details group that does not start with
 * a heading, loses its markers and reads as ordinary text.
 */
import { slugifyHeading } from "@/lib/headingSlug";

const OPEN = /^<!--\s*(details|faq|columns)\s*-->$/i;
const COLUMN = /^<!--\s*column\s*-->$/i;
const ANY = /^<!--\s*\/?(details|faq|columns|column)\s*-->$/i;
const MAX_COLUMNS = 4;

type MdNode = {
  type: string;
  value?: string;
  depth?: number;
  children?: MdNode[];
  data?: Record<string, unknown>;
};

/** The name of the group a source line opens, for the table of contents:
 *  the headings of a details group are not sections (lib/headings.ts). */
export function foldOpenedBy(line: string): string | null {
  const name = OPEN.exec(line.trim())?.[1].toLowerCase();
  return name === "details" || name === "faq" ? name : null;
}

export function closesFold(line: string, name: string): boolean {
  return new RegExp(`^<!--\\s*/${name}\\s*-->$`, "i").test(line.trim());
}

export function remarkBlockGroups() {
  return (tree: MdNode) => {
    walk(tree);
  };
}

function comment(node: MdNode | undefined): string {
  return node?.type === "html" && typeof node.value === "string" ? node.value.trim() : "";
}

function walk(node: MdNode): void {
  const children = node.children;
  if (!children) return;
  for (let i = 0; i < children.length; i += 1) {
    const text = comment(children[i]);
    const name = OPEN.exec(text)?.[1].toLowerCase();
    if (name) {
      const end = closingIndex(children, i, name);
      const inner = end === -1 ? [] : children.slice(i + 1, end);
      const group = name === "columns" ? columns(inner) : folds(inner, name);
      if (group) children.splice(i, end - i + 1, group);
      else {
        // Not usable: without its markers it is ordinary text.
        if (end !== -1) children.splice(end, 1);
        children.splice(i, 1);
        i -= 1;
        continue;
      }
    } else if (ANY.test(text)) {
      children.splice(i, 1);
      i -= 1;
      continue;
    }
    walk(children[i]);
  }
}

/** The marker that closes this one, past groups of the same kind inside it. */
function closingIndex(children: MdNode[], start: number, name: string): number {
  let depth = 0;
  for (let i = start; i < children.length; i += 1) {
    const text = comment(children[i]);
    if (OPEN.exec(text)?.[1].toLowerCase() === name) depth += 1;
    else if (closesFold(text, name)) depth -= 1;
    if (depth === 0) return i;
  }
  return -1;
}

function element(tag: string, properties: Record<string, unknown>, children: MdNode[]): MdNode {
  return { type: "blockGroup", data: { hName: tag, hProperties: properties }, children };
}

function plainText(node: MdNode): string {
  if (typeof node.value === "string") return node.value;
  return (node.children ?? []).map(plainText).join("");
}

function folds(nodes: MdNode[], name: string): MdNode | null {
  const depth = nodes[0]?.type === "heading" ? nodes[0].depth : undefined;
  if (!depth) return null;
  const items: MdNode[] = [];
  for (const node of nodes) {
    if (node.type === "heading" && node.depth === depth) {
      items.push(
        // Its own address, so one answer can be linked to. The prefix keeps
        // it apart from the ids of the page's headings.
        element("details", { className: ["fold"], id: `q-${slugifyHeading(plainText(node))}` }, [
          element("summary", {}, node.children ?? []),
        ]),
      );
    } else {
      items[items.length - 1].children!.push(node);
    }
  }
  return element("div", { className: ["folds", `folds-${name}`] }, items);
}

function columns(nodes: MdNode[]): MdNode | null {
  const parts: MdNode[][] = [[]];
  let nested = 0;
  for (const node of nodes) {
    const text = comment(node);
    if (OPEN.exec(text)?.[1].toLowerCase() === "columns") nested += 1;
    else if (closesFold(text, "columns")) nested -= 1;
    if (nested === 0 && COLUMN.test(text) && parts.length < MAX_COLUMNS) parts.push([]);
    else parts[parts.length - 1].push(node);
  }
  const filled = parts.filter((part) => part.length > 0);
  if (filled.length < 2) return null;
  return element(
    "div",
    { className: ["columns"] },
    filled.map((part) => element("div", { className: ["column"] }, part)),
  );
}
