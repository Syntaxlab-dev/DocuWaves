import { parseNumber } from "@/lib/csv";

export type SortState = { column: number; down: boolean } | null;

/** Ascending, descending, then back to the order the author chose. */
export function nextSort(current: SortState, column: number): SortState {
  if (current?.column !== column) return { column, down: false };
  return current.down ? null : { column, down: true };
}

/** A number with a unit or currency around it: "12 MB", "€ 4.50". The unit
 *  has to be the same all the way down for the numbers to be comparable. */
function measure(cell: string): { unit: string; value: number } | null {
  const match = /^([^\d+-]*)([+-]?[\d.,\s\u00a0\u202f']*\d)\s*(\D*)$/.exec(cell.trim());
  if (!match) return null;
  const value = parseNumber(match[2], ";");
  return value === null ? null : { unit: `${match[1].trim()}|${match[3].trim()}`, value };
}

/** Which rows to show, in which order. */
export function arrange(rows: string[][], sort: SortState, filter: string, lang?: string): number[] {
  const words = filter.toLocaleLowerCase(lang).split(/\s+/).filter(Boolean);
  let order = rows.map((_, i) => i);
  if (words.length) {
    order = order.filter((i) => {
      const text = rows[i].join(" ").toLocaleLowerCase(lang);
      return words.every((word) => text.includes(word));
    });
  }
  if (!sort) return order;
  const cells = rows.map((row) => (row[sort.column] ?? "").trim());
  const measured = cells.map(measure);
  const units = new Set(measured.filter((_, i) => cells[i]).map((m) => m?.unit));
  const numeric = units.size === 1 && !units.has(undefined);
  const collator = new Intl.Collator(lang || undefined, { numeric: true });
  const sign = sort.down ? -1 : 1;
  return order.sort((a, b) => {
    // What is empty stays at the end, whichever way round.
    if (!cells[a] || !cells[b]) return Number(!cells[a]) - Number(!cells[b]) || a - b;
    const by = numeric ? measured[a]!.value - measured[b]!.value : collator.compare(cells[a], cells[b]);
    return by * sign || a - b;
  });
}
