import { useMemo, type ReactNode } from "react";
import { wordDiff } from "@/lib/textDiff";

/** Which of the four kinds of line this is. Order matters: `+++` and `---`
 *  are the diff's own file headers and would otherwise be read as an added
 *  and a removed line. Anything that is neither content nor a hunk header
 *  (`diff --git`, `index`, `similarity`/`rename`, `new file mode`, git's
 *  "\ No newline at end of file") is git talking about the file rather than
 *  quoting it. */
function diffLineClass(line: string): string {
  if (line.startsWith("@@")) return "diff-line diff-line-hunk";
  if (line.startsWith("+++") || line.startsWith("---")) return "diff-line diff-line-meta";
  if (line.startsWith("+")) return "diff-line diff-line-add";
  if (line.startsWith("-")) return "diff-line diff-line-del";
  if (line.startsWith(" ")) return "diff-line";
  return "diff-line diff-line-meta";
}

const isAdded = (line: string | undefined) => line?.startsWith("+") && !line.startsWith("+++");
const isRemoved = (line: string | undefined) => line?.startsWith("-") && !line.startsWith("---");

/** A paragraph with less than this in common was rewritten, and marking
 *  nearly every word of it helps nobody. In a short line (a title, a
 *  property) even one word that stayed is worth seeing. */
const ALIKE = 0.35;
const SHORT = 80;

/** Lines that replace one another, with the words that differ marked: a
 *  paragraph is one line of Markdown, and without this a changed comma looks
 *  like a rewritten paragraph. Keyed by line number. */
function changedWords(lines: string[]): Map<number, ReactNode> {
  const marked = new Map<number, ReactNode>();
  for (let i = 0; i < lines.length; i += 1) {
    if (!isRemoved(lines[i])) continue;
    const from = i;
    while (isRemoved(lines[i])) i += 1;
    const middle = i;
    while (isAdded(lines[i])) i += 1;
    for (let k = 0; from + k < middle && middle + k < i; k += 1) {
      const [before, after] = [lines[from + k].slice(1), lines[middle + k].slice(1)];
      const parts = wordDiff(before, after);
      const same = parts.reduce((n, p) => (p.kind === "same" ? n + p.value.trim().length : n), 0);
      const length = Math.max(before.length, after.length);
      if (same === 0 || (length > SHORT && same < ALIKE * length)) continue;
      const side = (sign: string, kind: "added" | "removed") => (
        <>
          {sign}
          {parts.map((part, n) =>
            part.kind === "same" ? part.value : part.kind === kind ? <mark key={n}>{part.value}</mark> : null,
          )}
        </>
      );
      marked.set(from + k, side("-", "removed"));
      marked.set(middle + k, side("+", "added"));
    }
    i -= 1;
  }
  return marked;
}

/** A unified diff, rendered by hand -- see the .diff-* rules in index.css for
 *  why there is no library here. Each line keeps its own leading +/-, so
 *  added and removed stay distinguishable without relying on the colour. */
export function DiffView({ diff }: { diff: string }) {
  const lines = useMemo(() => diff.replace(/\n+$/, "").split("\n"), [diff]);
  const marked = useMemo(() => changedWords(lines), [lines]);
  return (
    <div className="diff-view max-h-[26rem] overflow-y-auto rounded-lg border border-[var(--border)] bg-[var(--surface-2)] py-2">
      {lines.map((line, index) => (
        // An empty line still needs a box to draw its background in.
        <span key={index} className={diffLineClass(line)}>
          {marked.get(index) ?? (line || " ")}
        </span>
      ))}
    </div>
  );
}
