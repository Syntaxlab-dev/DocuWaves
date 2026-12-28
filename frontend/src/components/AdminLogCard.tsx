import { useEffect, useState } from "react";
import { Download } from "lucide-react";
import { Card, CardContent } from "@/components/ui/card";
import { PageHeader } from "@/components/ui/page-header";
import { Button } from "@/components/ui/button";
import { api, type AdminLogEntry } from "@/lib/api";
import { useI18n } from "@/lib/i18n";

const PAGE = 100;

/**
 * What administrators did to the instance: accounts, API tokens, branding
 * and exports (backend services/admin_log.py). Changes to the
 * documentation itself are commits and live in Activity instead.
 */
export function AdminLogCard() {
  const { t, lang } = useI18n();
  const [entries, setEntries] = useState<AdminLogEntry[] | null>(null);
  const [more, setMore] = useState(false);

  async function load(before?: number) {
    try {
      const r = await api.adminLog(PAGE, before);
      setEntries((current) => (before && current ? [...current, ...r.entries] : r.entries));
      setMore(r.entries.length === PAGE);
    } catch {
      setEntries((current) => current ?? []);
      setMore(false);
    }
  }

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps -- once, on mount
  }, []);

  const when = (iso: string) =>
    new Date(iso).toLocaleString(lang === "de" ? "de-DE" : "en-GB", { dateStyle: "medium", timeStyle: "short" });
  // A known action gets its sentence; one the backend recorded generically
  // ("POST /api/admin/...") is shown as it is.
  const label = (action: string) => {
    const key = `adminLog.action.${action}`;
    const text = t(key as never);
    return text === key ? action : text;
  };

  return (
    <>
      <PageHeader title={t("adminLog.title")} description={t("adminLog.intro")}>
        {entries && entries.length > 0 && (
          <Button variant="outline" size="sm" asChild>
            <a href={api.adminLogCsvUrl()} download>
              <Download className="h-3.5 w-3.5" /> {t("adminLog.csv")}
            </a>
          </Button>
        )}
      </PageHeader>
    <Card className="mb-4">
      <CardContent className="pt-5">
        {entries === null && <p className="text-sm text-[var(--muted)]">{t("common.loading")}</p>}
        {entries?.length === 0 && <p className="text-sm text-[var(--muted)]">{t("adminLog.none")}</p>}
        {entries && entries.length > 0 && (
          <ol className="flex flex-col divide-y divide-[var(--border)] rounded-lg border border-[var(--border)]">
            {entries.map((entry) => (
              <li key={entry.id} className="flex flex-wrap items-baseline gap-x-2 px-3 py-2 text-sm">
                <span className="font-medium">{entry.actor || "—"}</span>
                <span>{label(entry.action)}</span>
                {entry.target && <span className="font-medium">{entry.target}</span>}
                {entry.detail && <span className="text-[var(--muted)]">({entry.detail})</span>}
                <span className="flex-1" />
                <span className="text-xs text-[var(--muted)]">{entry.address}</span>
                <time className="shrink-0 text-xs text-[var(--muted)]" dateTime={entry.at}>
                  {when(entry.at)}
                </time>
              </li>
            ))}
          </ol>
        )}
        {more && entries && (
          <Button variant="outline" size="sm" className="mt-3" onClick={() => void load(entries[entries.length - 1].id)}>
            {t("adminLog.more")}
          </Button>
        )}
      </CardContent>
    </Card>
    </>
  );
}
