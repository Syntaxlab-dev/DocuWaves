import { useEffect, useState } from "react";
import { Card, CardContent } from "@/components/ui/card";
import { api, type PageViews } from "@/lib/api";
import { formatIsoDate } from "@/lib/dates";
import { useI18n } from "@/lib/i18n";

const SHOWN = 20;

/** Which pages are opened, and how often per day (backend
 *  services/page_views.py). Absent where nothing is counted, which is the
 *  default: the docs say how to switch it on. */
export function PageViewsCard() {
  const { t, lang } = useI18n();
  const [days, setDays] = useState(30);
  const [views, setViews] = useState<PageViews | null>(null);

  useEffect(() => {
    let current = true;
    api
      .adminPageViews(days)
      .then((r) => current && setViews(r))
      .catch(() => current && setViews(null));
    return () => {
      current = false;
    };
  }, [days]);

  if (!views?.enabled) return null;
  const most = Math.max(1, ...views.days.map((d) => d.views));
  const top = Math.max(1, ...views.pages.map((p) => p.views));
  const total = views.days.reduce((sum, d) => sum + d.views, 0);
  const day = (iso: string) => formatIsoDate(iso, lang);

  return (
    <Card className="mb-4">
      <CardContent className="pt-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h3 className="text-sm font-semibold">{t("pageViews.title")}</h3>
            <p className="mt-1 text-sm text-[var(--muted)]">{t("pageViews.hint")}</p>
          </div>
          <select
            value={days}
            onChange={(e) => setDays(Number(e.target.value))}
            aria-label={t("pageViews.period")}
            className="h-9 rounded-lg border border-[var(--border)] bg-[var(--surface)] px-2 text-sm"
          >
            {[7, 30, 90].map((n) => (
              <option key={n} value={n}>
                {t("pageViews.days").replace("{n}", String(n))}
              </option>
            ))}
          </select>
        </div>
        <p className="mt-4 text-3xl font-bold tracking-tight">
          {total.toLocaleString(lang)}{" "}
          <span className="text-sm font-normal text-[var(--muted)]">{t("pageViews.total")}</span>
        </p>
        <div aria-hidden="true">
          <div className="mt-3 flex h-24 items-end gap-0.5 border-b border-[var(--border)]">
            {views.days.map((d) => (
              // The whole column answers to the pointer, not just the bar.
              <div key={d.day} title={`${day(d.day)}: ${d.views}`} className="group flex h-full flex-1 items-end">
                <div
                  className="w-full rounded-t bg-[var(--accent)] group-hover:opacity-70"
                  style={{ height: d.views ? `max(2px, ${(d.views / most) * 100}%)` : 0 }}
                />
              </div>
            ))}
          </div>
          <p className="mt-1 flex justify-between text-xs text-[var(--muted)]">
            <span>{day(views.days[0].day)}</span>
            <span>{day(views.days[views.days.length - 1].day)}</span>
          </p>
        </div>
        <table className="sr-only">
          <caption>{t("pageViews.title")}</caption>
          <tbody>
            {views.days.map((d) => (
              <tr key={d.day}>
                <th scope="row">{day(d.day)}</th>
                <td>{d.views}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {views.pages.length === 0 && <p className="mt-3 text-sm text-[var(--muted)]">{t("pageViews.none")}</p>}
        <ol className="mt-5 grid gap-x-8 gap-y-1.5 md:grid-cols-2">
          {views.pages.slice(0, SHOWN).map((p) => (
            <li key={`${p.project_slug}/${p.page_slug}`} className="text-sm">
              <span className="flex justify-between gap-3">
                <a
                  href={`/p/${encodeURIComponent(p.project_slug)}/pages/${encodeURIComponent(p.page_slug)}`}
                  className="truncate hover:text-[var(--accent)]"
                >
                  {p.title || p.page_slug} <span className="text-[var(--muted)]">· {p.project_slug}</span>
                </a>
                <span
                  className="shrink-0 text-[var(--muted)] tabular-nums"
                  title={t("pageViews.before").replace("{n}", String(p.before))}
                >
                  {p.views.toLocaleString(lang)}
                </span>
              </span>
              <span aria-hidden="true" className="mt-0.5 block h-1 rounded-full bg-[var(--surface-2)]">
                <span className="block h-1 rounded-full bg-[var(--accent)]" style={{ width: `${(p.views / top) * 100}%` }} />
              </span>
            </li>
          ))}
        </ol>
      </CardContent>
    </Card>
  );
}
