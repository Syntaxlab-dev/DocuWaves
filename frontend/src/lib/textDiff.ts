/** What changed between two texts: by block of Markdown, and by word. */
export type Change<T> = { kind: "same" | "added" | "removed"; value: T };

/** Longest common subsequence. Pages are small enough for the plain table;
 *  beyond the cap everything between the common ends counts as replaced. */
const MAX_CELLS = 4_000_000;

export function diff<T>(before: T[], after: T[]): Change<T>[] {
  let start = 0;
  while (start < before.length && start < after.length && before[start] === after[start]) start += 1;
  let endA = before.length;
  let endB = after.length;
  while (endA > start && endB > start && before[endA - 1] === after[endB - 1]) {
    endA -= 1;
    endB -= 1;
  }
  const same = (values: T[]): Change<T>[] => values.map((value) => ({ kind: "same", value }));
  const a = before.slice(start, endA);
  const b = after.slice(start, endB);
  const middle: Change<T>[] = [];
  if (a.length * b.length > MAX_CELLS) {
    middle.push(...a.map((value) => ({ kind: "removed" as const, value })), ...b.map((value) => ({ kind: "added" as const, value })));
  } else {
    const width = b.length + 1;
    const table = new Uint32Array((a.length + 1) * width);
    for (let i = a.length - 1; i >= 0; i -= 1) {
      for (let j = b.length - 1; j >= 0; j -= 1) {
        table[i * width + j] =
          a[i] === b[j] ? table[(i + 1) * width + j + 1] + 1 : Math.max(table[(i + 1) * width + j], table[i * width + j + 1]);
      }
    }
    let i = 0;
    let j = 0;
    while (i < a.length || j < b.length) {
      if (i < a.length && j < b.length && a[i] === b[j]) {
        middle.push({ kind: "same", value: a[i] });
        i += 1;
        j += 1;
      } else if (i < a.length && (j === b.length || table[(i + 1) * width + j] >= table[i * width + j + 1])) {
        middle.push({ kind: "removed", value: a[i] });
        i += 1;
      } else {
        middle.push({ kind: "added", value: b[j] });
        j += 1;
      }
    }
  }
  return [...same(before.slice(0, start)), ...middle, ...same(before.slice(endA))];
}

/** Words and the spaces between them, neighbours of one kind joined. */
export function wordDiff(before: string, after: string): Change<string>[] {
  const words = (text: string) => text.match(/\s+|[\p{L}\p{N}_]+|[^\s\p{L}\p{N}_]/gu) ?? [];
  const out: Change<string>[] = [];
  for (const change of diff(words(before), words(after))) {
    const last = out[out.length - 1];
    if (last?.kind === change.kind) last.value += change.value;
    else out.push({ ...change });
  }
  return out;
}

const FENCE = /^ {0,3}(`{3,}|~{3,})/;

/** Markdown cut at its blank lines, code blocks in one piece. */
export function markdownBlocks(markdown: string): string[] {
  const blocks: string[] = [];
  let current: string[] = [];
  let fence = "";
  const push = () => {
    if (current.some((line) => line.trim())) blocks.push(current.join("\n").trimEnd());
    current = [];
  };
  for (const line of markdown.replace(/\r\n?/g, "\n").split("\n")) {
    const mark = FENCE.exec(line)?.[1];
    if (fence) {
      current.push(line);
      if (mark && mark[0] === fence[0] && mark.length >= fence.length && !line.trim().slice(mark.length)) fence = "";
      continue;
    }
    if (mark) fence = mark;
    if (!line.trim()) push();
    else current.push(line);
  }
  push();
  return blocks;
}

export type BlockChange =
  | { kind: "same"; blocks: string[] }
  | { kind: "added" | "removed"; block: string }
  | { kind: "changed"; before: string; after: string };

/** How much of the longer of two blocks is in both, 0 to 1. */
function likeness(a: string, b: string): number {
  const shared = wordDiff(a, b).reduce((n, c) => (c.kind === "same" ? n + c.value.trim().length : n), 0);
  return shared / Math.max(a.length, b.length, 1);
}

/** Block by block; a removed block and a similar one added in its place are
 *  one changed block. */
export function blockDiff(before: string, after: string): BlockChange[] {
  const changes = diff(markdownBlocks(before), markdownBlocks(after));
  const out: BlockChange[] = [];
  for (let i = 0; i < changes.length; ) {
    if (changes[i].kind === "same") {
      const blocks: string[] = [];
      while (changes[i]?.kind === "same") blocks.push(changes[i++].value);
      out.push({ kind: "same", blocks });
      continue;
    }
    const removed: string[] = [];
    const added: string[] = [];
    while (changes[i] && changes[i].kind !== "same") {
      (changes[i].kind === "removed" ? removed : added).push(changes[i].value);
      i += 1;
    }
    for (const block of removed) {
      const twin = added.findIndex((other) => likeness(block, other) > 0.4);
      if (twin === -1) {
        out.push({ kind: "removed", block });
        continue;
      }
      // What stands before the twin was added before it.
      added.splice(0, twin).forEach((other) => out.push({ kind: "added", block: other }));
      out.push({ kind: "changed", before: block, after: added.shift()! });
    }
    added.forEach((block) => out.push({ kind: "added", block }));
  }
  return out;
}
