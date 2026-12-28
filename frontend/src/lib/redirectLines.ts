import type { Redirect } from "@/lib/api";

/** The site's redirects as text, one `old new` per line: what somebody
 *  moving a site has is a list, and a list is pasted, not typed row by row.
 *  A space cannot be part of an address, so it separates the two. */
export function toLines(redirects: Redirect[]): string {
  return redirects.map((r) => `${r.source.replaceAll(" ", "%20")} ${r.target}`).join("\n");
}

/** The redirects in `text`, and the 1-based number of the first line that is
 *  not one (null when all are). Blank lines are skipped; `->`, `=>` or a tab
 *  (two columns copied from a spreadsheet) between the two is fine. */
export function fromLines(text: string): { redirects: Redirect[]; badLine: number | null } {
  const redirects: Redirect[] = [];
  let badLine: number | null = null;
  text.split("\n").forEach((line, index) => {
    const parts = line.split(/\s+/).filter((part) => part && part !== "->" && part !== "=>");
    if (parts.length === 0) return;
    if (parts.length === 2) redirects.push({ source: parts[0], target: parts[1] });
    else badLine ??= index + 1;
  });
  return { redirects, badLine };
}
