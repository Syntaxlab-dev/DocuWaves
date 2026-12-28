import type { StorageUsage } from "@/lib/api";
import { humanBytes } from "@/lib/bytes";
import { useI18n } from "@/lib/i18n";

/** Where the space goes: one row per project, the history, the database,
 *  and the files worth looking at first (backend services/storage.py). */
export function StorageOverview({ usage }: { usage: StorageUsage }) {
  const { t, lang } = useI18n();
  const rows = [
    ...usage.projects.map((p) => ({
      name: p.name || p.slug || t("storage.shared"),
      bytes: p.text_bytes + p.file_bytes,
      note: t("storage.files").replace("{n}", String(p.files)),
    })),
    { name: t("storage.history"), bytes: usage.history_bytes, note: "" },
    { name: t("storage.database"), bytes: usage.database_bytes, note: "" },
  ].filter((row) => row.bytes > 0);
  if (rows.length === 0) return null;
  const most = Math.max(...rows.map((r) => r.bytes));
  return (
    <section>
      <h2 className="mb-2 text-sm font-semibold">{t("storage.title")}</h2>
      <ul className="grid gap-x-8 gap-y-2 md:grid-cols-2">
        {rows.map((row) => (
          <li key={row.name} className="text-sm">
            <span className="flex justify-between gap-3">
              <span className="truncate">
                {row.name} {row.note && <span className="text-[var(--muted)]">· {row.note}</span>}
              </span>
              <span className="shrink-0 text-[var(--muted)] tabular-nums">{humanBytes(row.bytes, lang)}</span>
            </span>
            <span aria-hidden="true" className="mt-0.5 block h-1 rounded-full bg-[var(--surface-2)]">
              <span className="block h-1 rounded-full bg-[var(--accent)]" style={{ width: `${(row.bytes / most) * 100}%` }} />
            </span>
          </li>
        ))}
      </ul>
      {usage.biggest.length > 0 && (
        <details className="mt-3 text-sm">
          <summary className="cursor-pointer text-[var(--accent)]">{t("storage.biggest")}</summary>
          <ol className="mt-2 divide-y divide-[var(--border)] rounded-lg border border-[var(--border)]">
            {usage.biggest.map((file) => (
              <li key={file.path} className="flex justify-between gap-3 px-3 py-1.5">
                <span className="min-w-0 break-all">{file.path}</span>
                <span className="shrink-0 text-[var(--muted)] tabular-nums">{humanBytes(file.bytes, lang)}</span>
              </li>
            ))}
          </ol>
        </details>
      )}
    </section>
  );
}
