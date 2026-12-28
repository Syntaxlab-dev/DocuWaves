import { Link } from "react-router-dom";
import { useI18n } from "@/lib/i18n";
import { PageHeader } from "@/components/ui/page-header";
import { useAreas } from "@/pages/admin/areas";

/** /admin/settings: every settings area with a line on what it is for, so
 *  nobody has to open "Diagnostics" to learn that backups are in there. */
export function SettingsHome({ isAdmin, canWrite }: { isAdmin: boolean; canWrite: boolean }) {
  const { t } = useI18n();
  const { settings } = useAreas(isAdmin, canWrite);
  return (
    <>
      <PageHeader title={t("settings.title")} description={t("settings.intro")} />
      <div className="space-y-10">
        {settings.map((group) => (
          <section key={group.label}>
            <h2 className="text-lg font-semibold">{group.label}</h2>
            <div className="mt-3 grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
              {group.areas.map((area) => (
                <Link
                  key={area.to}
                  to={area.to}
                  className="lift flex items-start gap-4 rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-5"
                >
                  <span className="grid h-11 w-11 shrink-0 place-items-center rounded-xl bg-[var(--accent-soft)] text-[var(--accent)]">
                    <area.icon className="h-5 w-5" />
                  </span>
                  <span className="min-w-0">
                    <span className="block font-semibold">{area.label}</span>
                    <span className="mt-0.5 block text-sm text-[var(--muted)]">{area.hint}</span>
                  </span>
                </Link>
              ))}
            </div>
          </section>
        ))}
      </div>
    </>
  );
}
