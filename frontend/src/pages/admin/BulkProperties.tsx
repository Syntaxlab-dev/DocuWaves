// The properties worth setting for many pages at once. An empty field here
// means "leave it as it is", never "take it away": with ten different pages
// behind it, nothing else could be meant.
import { useState, type FormEvent } from "react";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import type { PageMeta } from "@/lib/api";
import { useI18n } from "@/lib/i18n";

export function BulkProperties({
  count,
  onClose,
  onSubmit,
}: {
  count: number;
  onClose: () => void;
  onSubmit: (meta: PageMetaChange, addTags: string[]) => void;
}) {
  const { t } = useI18n();
  const [status, setStatus] = useState("");
  const [owner, setOwner] = useState("");
  const [tags, setTags] = useState("");
  const addTags = tags.split(",").map((tag) => tag.trim()).filter(Boolean);
  const nothing = !status && !owner.trim() && addTags.length === 0;

  function submit(e: FormEvent) {
    e.preventDefault();
    onSubmit(
      {
        ...(status ? { status: (status === "none" ? "" : status) as PageMetaChange["status"] } : {}),
        ...(owner.trim() ? { owner: owner.trim() } : {}),
      },
      addTags,
    );
  }

  return (
    <Dialog
      title={t("bulkProps.title").replace("{n}", String(count))}
      description={t("bulkProps.intro")}
      onClose={onClose}
    >
      <form onSubmit={submit} className="flex flex-col gap-4">
        <label className="flex flex-col gap-1.5 text-sm font-medium">
          {t("bulkProps.tags")}
          <Input value={tags} placeholder={t("pageMeta.tagsHint")} onChange={(e) => setTags(e.target.value)} />
        </label>
        <label className="flex flex-col gap-1.5 text-sm font-medium">
          {t("pageMeta.status")}
          <select
            value={status}
            onChange={(e) => setStatus(e.target.value)}
            className="h-10 w-full rounded-lg border border-[var(--border)] bg-[var(--surface)] px-3 text-sm"
          >
            <option value="">{t("bulkProps.keep")}</option>
            <option value="none">{t("pageMeta.statusNone")}</option>
            <option value="new">{t("pageStatus.new")}</option>
            <option value="beta">{t("pageStatus.beta")}</option>
            <option value="deprecated">{t("pageStatus.deprecated")}</option>
          </select>
        </label>
        <label className="flex flex-col gap-1.5 text-sm font-medium">
          {t("pageMeta.owner")}
          <Input value={owner} maxLength={80} placeholder={t("bulkProps.keep")} onChange={(e) => setOwner(e.target.value)} />
        </label>
        <div className="mt-1 flex justify-end gap-2">
          <Button type="button" variant="ghost" onClick={onClose}>
            {t("common.cancel")}
          </Button>
          <Button type="submit" disabled={nothing}>
            {t("bulkProps.submit")}
          </Button>
        </div>
      </form>
    </Dialog>
  );
}

export type PageMetaChange = Partial<Omit<PageMeta, "status">> & { status?: PageMeta["status"] | "" };
