/** Rows of a small table typed or pasted as CSV, for ```csv table and
 *  ```chart blocks. Quotes as in RFC 4180. */
export type Csv = { rows: string[][]; delimiter: string };

const DELIMITERS = ["\t", ";", ","];

export function parseCsv(source: string): Csv {
  const text = source.replace(/\r\n?/g, "\n").replace(/\n+$/, "");
  const firstLine = text.split("\n", 1)[0].replace(/"[^"]*"/g, "");
  // The first that occurs in the first line: a spreadsheet pastes tabs, a
  // German Excel writes semicolons because its numbers have commas.
  const delimiter = DELIMITERS.find((d) => firstLine.includes(d)) ?? ",";
  const rows: string[][] = [];
  let row: string[] = [];
  let cell = "";
  let quoted = false;
  for (let i = 0; i < text.length; i += 1) {
    const c = text[i];
    if (quoted) {
      if (c === '"' && text[i + 1] === '"') {
        cell += '"';
        i += 1;
      } else if (c === '"') quoted = false;
      else cell += c;
    } else if (c === '"' && cell.trim() === "") {
      quoted = true;
      cell = "";
    } else if (c === delimiter) {
      row.push(cell.trim());
      cell = "";
    } else if (c === "\n") {
      row.push(cell.trim());
      rows.push(row);
      row = [];
      cell = "";
    } else cell += c;
  }
  row.push(cell.trim());
  rows.push(row);
  const filled = rows.filter((cells) => cells.some((value) => value !== ""));
  const width = Math.max(0, ...filled.map((cells) => cells.length));
  return { rows: filled.map((cells) => [...cells, ...Array<string>(width - cells.length).fill("")]), delimiter };
}

/** A cell as a number, or null. A comma is the decimal sign only where it
 *  cannot be the delimiter and is written like one ("12,5", "1.234,5"). */
export function parseNumber(value: string, delimiter: string): number | null {
  let text = value.replace(/[\s\u00a0\u202f']/g, "").replace(/%$/, "");
  if (delimiter !== "," && /^[+-]?\d{1,3}(\.\d{3})*,\d+$|^[+-]?\d+,\d+$/.test(text)) {
    text = text.replaceAll(".", "").replace(",", ".");
  } else if (/^[+-]?\d{1,3}(,\d{3})+(\.\d+)?$/.test(text)) text = text.replaceAll(",", "");
  return /^[+-]?(\d+\.?\d*|\.\d+)$/.test(text) ? Number(text) : null;
}
