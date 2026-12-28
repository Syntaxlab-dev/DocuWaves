import { useEffect, useState } from "react";
import { toast } from "sonner";
import { askConfirm } from "@/components/ConfirmDialog";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { api, ApiError, type SearchStats } from "@/lib/api";
import { usePermissions } from "@/lib/auth";
import { useI18n } from "@/lib/i18n";

const SHOWN = 20;

/** What readers searched for and found, the most frequent first (backend
 *  services/search_stats.py). The gaps have their own list above this one. */
export function SearchStatsCard() {
  const { t } = useI18n();
  const { isAdmin } = usePermissions();
  const [stats, setStats] = useState<SearchStats | null>(null);

  useEffect(() => {
    api.adminSearchStats().then(setStats).catch(() => setStats(null));
  }, []);

  if (!stats) return null;
  const most = Math.max(1, ...stats.searches.map((s) => s.hits));

  async function clear() {
    if (!(await askConfirm({ title: t("searchStats.clearConfirm"), confirmLabel: t("searchStats.clear"), danger: true }))) return;
    try {
      await api.adminClearSearchStats();
      setStats({ ...stats!, searches: [], months: [] });
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : t("common.error"));
    }
  }

  return (
    <Card className="mb-4">
      <CardContent className="pt-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h3 className="text-sm font-semibold">{t("searchStats.title")}</h3>
            <p className="mt-1 text-sm text-[var(--muted)]">{t("searchStats.hint")}</p>
          </div>
          {isAdmin && stats.searches.length > 0 && (
            <Button size="sm" variant="outline" onClick={() => void clear()}>
              {t("searchStats.clear")}
            </Button>
          )}
        </div>
        {stats.searches.length === 0 && (
          <p className="mt-3 text-sm text-[var(--muted)]">{t(stats.enabled ? "searchStats.none" : "searchStats.off")}</p>
        )}
        <ol className="mt-3 grid gap-x-8 gap-y-1.5 md:grid-cols-2">
          {stats.searches.slice(0, SHOWN).map((s) => (
            <li key={`${s.query}/${s.language}/${s.project_slug}`} className="text-sm">
              <span className="flex justify-between gap-3">
                <span className="truncate">
                  {s.query}
                  {s.project_slug && <span className="text-[var(--muted)]"> · {s.project_slug}</span>}
                </span>
                <span className="tabular-nums text-[var(--muted)]">{s.hits}</span>
              </span>
              <span aria-hidden="true" className="mt-0.5 block h-1 rounded-full bg-[var(--surface-2)]">
                <span className="block h-1 rounded-full bg-[var(--accent)]" style={{ width: `${(s.hits / most) * 100}%` }} />
              </span>
            </li>
          ))}
        </ol>
      </CardContent>
    </Card>
  );
}
