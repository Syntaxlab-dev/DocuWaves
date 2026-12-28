import { parseCsv, parseNumber } from "@/lib/csv";

/** Rows as a table, the first one as its head. A column of numbers is set
 *  flush right, so they can be compared by eye. */
export function DataTable({ rows, delimiter, caption }: { rows: string[][]; delimiter: string; caption?: string }) {
  const [head, ...body] = rows;
  if (!head) return null;
  const numeric = head.map(
    (_, column) => body.length > 0 && body.every((row) => !row[column] || parseNumber(row[column], delimiter) !== null),
  );
  const align = (column: number) => (numeric[column] ? { textAlign: "right" as const } : undefined);
  return (
    <div className="table-wrap">
      <table>
        {caption && <caption>{caption}</caption>}
        <thead>
          <tr>
            {head.map((cell, i) => (
              <th key={i} scope="col" style={align(i)}>
                {cell}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {body.map((row, r) => (
            <tr key={r}>
              {row.map((cell, i) => (
                <td key={i} style={align(i)}>
                  {cell}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** A ```csv table block. Without `table` it stays a code block: a page may
 *  want to show what the file looks like. */
export function CsvTable({ source, title }: { source: string; title?: string }) {
  return <DataTable {...parseCsv(source)} caption={title} />;
}
