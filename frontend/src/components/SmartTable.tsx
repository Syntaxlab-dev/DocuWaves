import { Children, cloneElement, isValidElement, useState, type ReactElement, type ReactNode } from "react";
import { ArrowDown, ArrowUp, ArrowUpDown, Search } from "lucide-react";
import { useI18n } from "@/lib/i18n";
import { arrange, nextSort, type SortState } from "@/lib/tableSort";

/** Fewer rows are read at a glance; controls would only be in the way. */
const SORT_FROM = 4;
const FILTER_FROM = 10;

type Parent = ReactElement<{ children?: ReactNode }>;

const elements = (children: ReactNode): Parent[] => Children.toArray(children).filter((c): c is Parent => isValidElement(c));

/**
 * A table whose rows can be sorted by a click on a heading and, when there
 * are many, filtered. `children` are the thead and tbody as rendered, `rows`
 * the text of the body's cells in the same order: the rows are put in order,
 * never rebuilt, so links and code in the cells stay what they are.
 */
export function SmartTable({ rows, children }: { rows: string[][]; children: ReactNode }) {
  const { t, lang } = useI18n();
  const [sort, setSort] = useState<SortState>(null);
  const [filter, setFilter] = useState("");
  const parts = elements(children);
  const head = parts.find((p) => p.type === "thead");
  const body = parts.find((p) => p.type === "tbody");
  if (!head || !body || rows.length < SORT_FROM) {
    return (
      <div className="table-wrap">
        <table>{children}</table>
      </div>
    );
  }

  const shown = arrange(rows, sort, filter, lang);
  const bodyRows = elements(body.props.children);
  const headRows = elements(head.props.children).map((row) =>
    cloneElement(
      row,
      {},
      elements(row.props.children).map((cell, column) => {
        const active = sort?.column === column;
        const Icon = !active ? ArrowUpDown : sort.down ? ArrowDown : ArrowUp;
        return cloneElement(
          cell as ReactElement<Record<string, unknown>>,
          { key: column, "aria-sort": active ? (sort.down ? "descending" : "ascending") : undefined },
          // A heading without words has nothing to call the button.
          Children.count(cell.props.children) === 0 ? null : (
            <button type="button" className="table-sort" title={t("table.sort")} onClick={() => setSort(nextSort(sort, column))}>
              <span>{cell.props.children}</span>
              <Icon className="table-sort-icon" data-active={active || undefined} aria-hidden="true" />
            </button>
          ),
        );
      }),
    ),
  );

  return (
    <>
      {rows.length >= FILTER_FROM && (
        <div className="table-filter reader-chrome">
          <Search className="h-4 w-4" aria-hidden="true" />
          <input
            type="search"
            value={filter}
            placeholder={t("table.filter")}
            aria-label={t("table.filter")}
            onChange={(e) => setFilter(e.target.value)}
          />
          <span role="status">
            {filter.trim() && t("table.shown").replace("{n}", String(shown.length)).replace("{total}", String(rows.length))}
          </span>
        </div>
      )}
      <div className="table-wrap">
        <table>
          {parts.map((part) =>
            part === head ? cloneElement(head, {}, headRows) : part === body ? cloneElement(body, {}, shown.map((i) => bodyRows[i])) : part,
          )}
        </table>
      </div>
    </>
  );
}
