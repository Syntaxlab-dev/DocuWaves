import type { SearchPin, SearchSettings } from "@/lib/api";

/** Synonyms as text, one group per line: `Passwort, Kennwort`. */
export function synonymsToLines(groups: string[][]): string {
  return groups.map((group) => group.join(", ")).join("\n");
}

export function synonymsFromLines(text: string): string[][] {
  return text
    .split("\n")
    .map((line) => line.split(/[,;=]/).map((word) => word.trim()).filter(Boolean))
    .filter((group) => group.length > 0);
}

/** Pinned results as text, one per line: `backup = /p/guide/pages/backups`,
 *  with further pages after a space. */
export function pinsToLines(pins: SearchPin[]): string {
  return pins.map((pin) => `${pin.query} = ${pin.pages.join(" ")}`).join("\n");
}

export function pinsFromLines(text: string): { pins: SearchPin[]; badLine: number | null } {
  const pins: SearchPin[] = [];
  let badLine: number | null = null;
  text.split("\n").forEach((line, index) => {
    if (!line.trim()) return;
    // The address as copied from the browser is fine: only its path counts.
    const at = line.indexOf("=");
    const query = at === -1 ? "" : line.slice(0, at).trim();
    const pages = at === -1 ? [] : line.slice(at + 1).split(/\s+/).filter(Boolean).map(pathOf);
    if (query && pages.length > 0) pins.push({ query, pages });
    else badLine ??= index + 1;
  });
  return { pins, badLine };
}

function pathOf(address: string): string {
  if (!/^https?:\/\//i.test(address)) return address;
  try {
    const path = new URL(address).pathname;
    // `/de/p/...`: the language is the reader's, not the page's.
    return path.replace(/^\/[a-z]{2}(?=\/p\/)/, "");
  } catch {
    return address;
  }
}

export function settingsFromText(synonyms: string, pins: string): { settings: SearchSettings; badLine: number | null } {
  const parsed = pinsFromLines(pins);
  return { settings: { synonyms: synonymsFromLines(synonyms), pins: parsed.pins }, badLine: parsed.badLine };
}
