import { TriangleAlert } from "lucide-react";
import type { PageMeta, PageStatus } from "@/lib/api";
import { formatIsoDate } from "@/lib/dates";
import { useI18n } from "@/lib/i18n";
import { cn } from "@/lib/utils";

const COLOR: Record<PageStatus, string> = {
  new: "bg-[var(--success-soft)] text-[var(--success)]",
  beta: "bg-[var(--accent-soft)] text-[var(--accent)]",
  deprecated: "bg-[var(--warning-soft)] text-[var(--warning)]",
};

/** What state the thing a page describes is in, beside its title and in the
 *  contents. Nothing for the usual page, which says nothing about it. */
export function StatusBadge({ status }: { status?: PageStatus | "" }) {
  const { t } = useI18n();
  if (!status) return null;
  return (
    <span
      className={cn(
        "ml-2 inline-block rounded-full px-2 align-middle text-[11px] font-medium leading-5 tracking-normal",
        COLOR[status],
      )}
    >
      {t(`pageStatus.${status}`)}
    </span>
  );
}

/** What a reader has to know before trusting the text: that it is out of
 *  date by its own account. */
export function PageNotices({ meta }: { meta?: PageMeta }) {
  const { t, lang } = useI18n();
  const today = new Date().toISOString().slice(0, 10);
  const notes = [
    meta?.status === "deprecated" ? t("page.deprecated") : "",
    meta?.expires && meta.expires < today ? t("page.expired").replace("{date}", formatIsoDate(meta.expires, lang)) : "",
  ].filter(Boolean);
  if (notes.length === 0) return null;
  return (
    <p className="mb-5 flex gap-2 rounded-lg bg-[var(--warning-soft)] px-3 py-2 text-sm text-[var(--warning)]">
      <TriangleAlert className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
      <span>{notes.join(" ")}</span>
    </p>
  );
}
