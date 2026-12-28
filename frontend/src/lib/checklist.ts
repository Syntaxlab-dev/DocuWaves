/** Ticks in checklists, per page, in the reader's own browser. */
const STORAGE_KEY = "docuwaves.checklists";
const MAX_PAGES = 100;

function load(): Record<string, string[]> {
  try {
    const raw: unknown = JSON.parse(localStorage.getItem(STORAGE_KEY) ?? "{}");
    return raw && typeof raw === "object" && !Array.isArray(raw) ? (raw as Record<string, string[]>) : {};
  } catch {
    // Blocked or broken storage: the boxes work, they are just not remembered.
    return {};
  }
}

export function readTicks(page: string): string[] {
  const ticks = load()[page];
  return Array.isArray(ticks) ? ticks.filter((tick) => typeof tick === "string") : [];
}

export function writeTicks(page: string, ticks: string[]): void {
  const { [page]: _before, ...others } = load();
  void _before;
  // The newest last; the oldest pages go when there are too many.
  const pages = [...Object.entries(others), ...(ticks.length ? [[page, ticks] as [string, string[]]] : [])];
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(Object.fromEntries(pages.slice(-MAX_PAGES))));
  } catch {
    // see load()
  }
}
