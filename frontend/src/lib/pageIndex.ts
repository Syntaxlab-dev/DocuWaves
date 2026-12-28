import type { IndexEntry } from "@/lib/api";

/** The letter a title is filed under: "Übersicht" with U, as in a printed
 *  index, and everything that starts with no letter under "#". */
export function letterOf(title: string): string {
  const first = title.trim().normalize("NFKD").match(/[\p{L}\p{N}]/u)?.[0] ?? "";
  return /\p{L}/u.test(first) ? first.toUpperCase() : "#";
}

export function byLetter(pages: IndexEntry[], locale: string): [string, IndexEntry[]][] {
  const groups = new Map<string, IndexEntry[]>();
  const sorted = [...pages].sort((a, b) => a.title.localeCompare(b.title, locale, { numeric: true }));
  for (const page of sorted) {
    const letter = letterOf(page.title);
    groups.set(letter, [...(groups.get(letter) ?? []), page]);
  }
  // "#" last: whoever opens an index looks for a letter.
  return [...groups].sort(([a], [b]) => Number(a === "#") - Number(b === "#") || a.localeCompare(b, locale));
}

/** Every tag with its number of pages, alphabetically. "Setup" and "setup"
 *  are one tag, shown the way it was met first. */
export function tagCounts(pages: IndexEntry[], locale: string): [string, number][] {
  const counts = new Map<string, [string, number]>();
  for (const page of pages) {
    for (const tag of page.tags) {
      const key = tag.toLowerCase();
      const entry = counts.get(key) ?? [tag, 0];
      counts.set(key, [entry[0], entry[1] + 1]);
    }
  }
  return [...counts.values()].sort(([a], [b]) => a.localeCompare(b, locale));
}
