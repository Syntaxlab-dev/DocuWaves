import { parseCsv, parseNumber } from "@/lib/csv";

/** As many series as there are colours a colour-blind reader can still tell
 *  apart (index.css --series-*). */
export const MAX_SERIES = 4;
export const MAX_POINTS = 60;

export type ChartData = {
  labels: string[];
  /** A missing or unreadable value is null: a gap, never a zero. */
  series: { name: string; values: (number | null)[] }[];
  rows: string[][];
  delimiter: string;
};

/** The table behind a ```chart block: the first column names the points, every
 *  other column is a series. Null when there is nothing to draw. */
export function chartData(source: string): ChartData | null {
  const { rows, delimiter } = parseCsv(source);
  const [head, ...body] = rows;
  if (!head || head.length < 2 || head.length > MAX_SERIES + 1 || body.length === 0 || body.length > MAX_POINTS) return null;
  const series = head.slice(1).map((name, i) => ({ name, values: body.map((row) => parseNumber(row[i + 1], delimiter)) }));
  if (!series.some((s) => s.values.some((v) => v !== null))) return null;
  return { labels: body.map((row) => row[0]), series, rows, delimiter };
}

/** Round steps from at or below the smallest value (0 at most) to at or
 *  above the largest. */
export function ticks(values: (number | null)[], wanted = 5): number[] {
  const known = values.filter((v): v is number => v !== null);
  const low = Math.min(0, ...known);
  const high = Math.max(0, ...known);
  const span = high - low || 1;
  const power = 10 ** Math.floor(Math.log10(span / wanted));
  const step = [1, 2, 5, 10].map((factor) => factor * power).find((s) => span / s <= wanted) ?? 10 * power;
  const first = Math.floor(low / step);
  const last = Math.max(first + 1, Math.ceil(high / step));
  // From whole numbers of steps, so 0.1 + 0.2 never shows.
  return Array.from({ length: last - first + 1 }, (_, i) => Number(((first + i) * step).toPrecision(12)));
}
