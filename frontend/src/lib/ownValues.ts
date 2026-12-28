/**
 * Values of the reader's own in the examples of a page:
 *
 *     <!-- values -->
 *
 *     - **Your domain**: `docs.example.com`
 *     - **Port**: `8000`
 *
 * shows a field for each entry, and what is typed there replaces the example
 * value in every piece of code on the page. Elsewhere Markdown is shown the
 * list stays a list that names the example values, which is what a reader
 * without this feature needs to know anyway.
 *
 * Kept under the example value, in the reader's browser: every page that
 * writes `docs.example.com` and offers the field shows the same own domain.
 */
import { useSyncExternalStore } from "react";
import { readStored, writeStored } from "@/lib/theme";

export type ValueField = { label: string; example: string };
export type OwnValues = Record<string, string>;

const KEY = "docuwaves-values";
const MAX_LENGTH = 200;
const listeners = new Set<() => void>();

function load(): OwnValues {
  try {
    const raw: unknown = JSON.parse(readStored(KEY) ?? "{}");
    if (!raw || typeof raw !== "object" || Array.isArray(raw)) return {};
    return Object.fromEntries(Object.entries(raw).filter((e): e is [string, string] => typeof e[1] === "string"));
  } catch {
    return {};
  }
}

let current = load();

export function setOwnValue(example: string, value: string): void {
  // One line: a line break in a command would run what follows it.
  const clean = value.replace(/[\r\n]+/g, " ").trim().slice(0, MAX_LENGTH);
  const { [example]: _before, ...others } = current;
  void _before;
  current = clean && clean !== example ? { ...others, [example]: clean } : others;
  writeStored(KEY, JSON.stringify(current));
  listeners.forEach((listener) => listener());
}

export function useOwnValues(): OwnValues {
  return useSyncExternalStore(
    (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    () => current,
  );
}

/** The example values in `code` replaced. All in one pass, so a value typed
 *  for one field is never taken for the example of another; and only where
 *  the example stands alone, so port 8000 leaves 18000 as it is. */
export function fillIn(code: string, fields: ValueField[], values: OwnValues): string {
  const own = fields.filter((f) => Object.hasOwn(values, f.example)).sort((a, b) => b.example.length - a.example.length);
  if (!own.length) return code;
  const escaped = own.map((f) => f.example.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
  return code.replace(new RegExp(`(?<![\\p{L}\\p{N}])(?:${escaped.join("|")})(?![\\p{L}\\p{N}])`, "gu"), (hit) => values[hit] ?? hit);
}

type MdNode = { type: string; value?: string; lang?: string | null; children?: MdNode[]; data?: { hProperties?: Record<string, unknown> } };

const PICTURES = new Set(["mermaid", "openapi", "chart", "csv"]);

/** Runs after remarkBlocks, which turned the marked list into the fields. */
export function remarkOwnValues(values: OwnValues) {
  return () => (tree: MdNode) => {
    const fields: ValueField[] = [];
    const code: MdNode[] = [];
    const walk = (node: MdNode) => {
      const found = node.data?.hProperties?.dataValues;
      if (typeof found === "string") {
        fields.push(...(JSON.parse(found) as ValueField[]));
        return;
      }
      if (node.type === "inlineCode" || (node.type === "code" && !PICTURES.has(node.lang ?? ""))) code.push(node);
      node.children?.forEach(walk);
    };
    walk(tree);
    for (const node of code) node.value = fillIn(node.value ?? "", fields, values);
  };
}
