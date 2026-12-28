import { diff } from "@/lib/textDiff";

const CONTEXT = 3;

/** Two texts as the lines of a unified diff, the unchanged parts between two
 *  changes shortened. "" when they are the same. */
export function unifiedDiff(before: string, after: string): string {
  const changes = diff(before.split("\n"), after.split("\n"));
  const near = new Set<number>();
  changes.forEach((change, i) => {
    if (change.kind === "same") return;
    for (let k = i - CONTEXT; k <= i + CONTEXT; k += 1) near.add(k);
  });
  const out: string[] = [];
  let skipped = false;
  changes.forEach((change, i) => {
    if (!near.has(i)) {
      skipped = true;
      return;
    }
    if (skipped) out.push("@@");
    skipped = false;
    out.push({ same: " ", added: "+", removed: "-" }[change.kind] + change.value);
  });
  return near.size ? out.join("\n") : "";
}
