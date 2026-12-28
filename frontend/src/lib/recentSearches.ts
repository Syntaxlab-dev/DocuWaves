// The last searches of this browser, for the quick search to offer again.
// Like the reading history next to it (lib/readerHistory.ts): kept here,
// never sent anywhere.
import { readStored, writeStored } from "@/lib/theme";

const KEY = "docuwaves-searches";
const SIZE = 5;

export function recentSearches(): string[] {
  try {
    const raw = JSON.parse(readStored(KEY) ?? "[]");
    return Array.isArray(raw) ? raw.filter((q): q is string => typeof q === "string").slice(0, SIZE) : [];
  } catch {
    return [];
  }
}

export function rememberSearch(query: string): void {
  const text = query.trim();
  if (text.length < 2) return;
  const others = recentSearches().filter((q) => q.toLowerCase() !== text.toLowerCase());
  writeStored(KEY, JSON.stringify([text, ...others].slice(0, SIZE)));
}

export function forgetSearches(): void {
  writeStored(KEY, "[]");
}
