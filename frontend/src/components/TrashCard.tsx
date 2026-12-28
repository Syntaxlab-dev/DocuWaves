import { useEffect, useState } from "react";
import { toast } from "sonner";
import { RotateCcw } from "lucide-react";
import { SkeletonLines } from "@/components/Skeleton";
import { Button } from "@/components/ui/button";
import { PageHeader } from "@/components/ui/page-header";
import { api, ApiError, type DeletedPage } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { relativeTime } from "@/lib/time";

/** Deleted pages, out of the content's own history (backend
 *  services/trash.py). A page comes back as a draft and opens at once. */
export function TrashCard({
  onRestored,
}: {
  onRestored: (page: { project_slug: string; category_id: number; slug: string; language: string }) => void;
}) {
  const { t, lang } = useI18n();
  const [pages, setPages] = useState<DeletedPage[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let current = true;
    api
      .adminTrash()
      .then((r) => current && setPages(r.pages))
      .catch(() => current && setFailed(true));
    return () => {
      current = false;
    };
  }, []);

  async function restore(page: DeletedPage) {
    setBusy(true);
    try {
      const back = await api.adminRestoreDeleted(page);
      toast.success(t("trash.restored").replace("{title}", page.title));
      onRestored(back);
    } catch (err) {
      const homeless = err instanceof ApiError && err.message === "no_category";
      toast.error(homeless ? t("trash.noCategory") : err instanceof ApiError ? err.message : t("common.error"));
      setBusy(false);
    }
  }

  return (
    <>
      <PageHeader title={t("trash.title")} description={t("trash.intro")} />
      {failed ? (
        <p className="text-[var(--muted)]">{t("common.error")}</p>
      ) : pages === null ? (
        <SkeletonLines rows={4} label={t("common.loading")} />
      ) : pages.length === 0 ? (
        <p className="rounded-2xl border border-[var(--border)] bg-[var(--surface)] px-6 py-10 text-center text-[var(--muted)]">
          {t("trash.empty")}
        </p>
      ) : (
        <ul className="divide-y divide-[var(--border)] overflow-hidden rounded-2xl border border-[var(--border)] bg-[var(--surface)]">
          {pages.map((page) => (
            <li key={`${page.sha}/${page.project_slug}/${page.slug}`} className="flex flex-wrap items-center gap-x-4 gap-y-2 px-5 py-3">
              <div className="min-w-0 flex-1 basis-56">
                <p className="truncate font-medium">{page.title}</p>
                <p className="text-sm text-[var(--muted)]">
                  {page.project_name},{" "}
                  {t("trash.deleted").replace("{when}", relativeTime(page.date, lang)).replace("{who}", page.author)}
                </p>
              </div>
              <Button
                size="sm"
                variant="outline"
                disabled={busy}
                aria-label={t("trash.restoreOne").replace("{title}", page.title)}
                onClick={() => void restore(page)}
              >
                <RotateCcw className="h-3.5 w-3.5" />
                {t("trash.restore")}
              </Button>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
