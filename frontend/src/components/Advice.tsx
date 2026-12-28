import { AlertTriangle, CircleCheck, CircleX, Lightbulb } from "lucide-react";
import { Link } from "react-router-dom";
import type { Advice as Entry } from "@/lib/api";
import { humanBytes } from "@/lib/bytes";
import { useI18n } from "@/lib/i18n";

/** What each finding (backend services/advice.py) means and what to do. An
 *  id this frontend doesn't know yet is left out rather than shown raw. */
const TEXTS = {
  maintenance_on: "advice.maintenance_on",
  disk_low: "advice.disk_low",
  repo_broken: "advice.repo_broken",
  remote_unreachable: "advice.remote_unreachable",
  no_remote: "advice.no_remote",
  conflicts: "advice.conflicts",
  no_base_url: "advice.no_base_url",
  insecure_cookie: "advice.insecure_cookie",
  webhooks_failing: "advice.webhooks_failing",
  tokens_expiring: "advice.tokens_expiring",
  no_second_factor: "advice.no_second_factor",
  no_mail: "advice.no_mail",
} as const;

/** Where in the admin area the next step is, where there is one. */
const PLACES: Partial<Record<keyof typeof TEXTS, string>> = {
  webhooks_failing: "/admin/webhooks",
  tokens_expiring: "/admin/tokens",
  no_second_factor: "/admin/account",
};

const LOOK = {
  error: { Icon: CircleX, color: "text-[var(--danger)]" },
  warning: { Icon: AlertTriangle, color: "text-[var(--warning)]" },
  hint: { Icon: Lightbulb, color: "text-[var(--accent)]" },
} as const;

export function Advice({ entries }: { entries: Entry[] }) {
  const { t, lang } = useI18n();
  const known = entries.filter((e): e is Entry & { id: keyof typeof TEXTS } => e.id in TEXTS);
  return (
    <section>
      <h2 className="mb-2 text-sm font-semibold">{t("advice.title")}</h2>
      {known.length === 0 ? (
        <p className="flex items-center gap-2 text-sm">
          <CircleCheck className="h-4 w-4 text-[var(--success)]" aria-hidden="true" /> {t("advice.none")}
        </p>
      ) : (
        <ul className="divide-y divide-[var(--border)] rounded-lg border border-[var(--border)]">
          {known.map((entry) => {
            const { Icon, color } = LOOK[entry.severity] ?? LOOK.hint;
            const place = PLACES[entry.id];
            return (
              <li key={entry.id} className="flex items-start gap-2.5 px-3 py-2.5 text-sm">
                <Icon className={`mt-0.5 h-4 w-4 shrink-0 ${color}`} aria-hidden="true" />
                <span className="min-w-0 flex-1">
                  <span className="sr-only">{t(`advice.${entry.severity}`)}: </span>
                  {t(TEXTS[entry.id])
                    .replace("{n}", String(entry.values.n ?? ""))
                    .replace("{name}", entry.values.name ?? "")
                    .replace("{free}", humanBytes(entry.values.free ?? 0, lang))}
                  {place && (
                    <>
                      {" "}
                      <Link to={place} className="text-[var(--accent)] underline underline-offset-2">
                        {t("advice.go")}
                      </Link>
                    </>
                  )}
                </span>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
