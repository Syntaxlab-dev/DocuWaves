import { useEffect, useState } from "react";
import { toast } from "sonner";
import { SlidersHorizontal } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { api, ApiError, type PageMeta, type PageStatus } from "@/lib/api";
import { useI18n } from "@/lib/i18n";

function names(text: string): string[] {
  return text
    .split(",")
    .map((name) => name.trim())
    .filter(Boolean);
}

/** What a search engine shows of a description before it cuts it off. */
const SHOWN = 160;

/**
 * A page's optional properties: its tags, its status, who looks after it and
 * until when it holds, the description and picture of a link
 * preview, whether search engines may list it, and further names it answers
 * to (backend content_files.META_KEYS). Folded away, because most pages need
 * none of it, and saved on its own: it is not part of the text.
 */
export function PageMetaPanel({ pageId, readOnly }: { pageId: number; readOnly: boolean }) {
  const { t } = useI18n();
  const [open, setOpen] = useState(false);
  const [ready, setReady] = useState(false);
  const [description, setDescription] = useState("");
  const [image, setImage] = useState("");
  const [noindex, setNoindex] = useState(false);
  const [aliases, setAliases] = useState("");
  const [tags, setTags] = useState("");
  const [status, setStatus] = useState<PageStatus | "">("");
  const [owner, setOwner] = useState("");
  const [expires, setExpires] = useState("");
  const [unpublish, setUnpublish] = useState(false);
  const [busy, setBusy] = useState(false);

  function show(meta: PageMeta) {
    setDescription(meta.description ?? "");
    setImage(meta.image ?? "");
    setNoindex(meta.noindex ?? false);
    setAliases((meta.aliases ?? []).join(", "));
    setTags((meta.tags ?? []).join(", "));
    setStatus(meta.status ?? "");
    setOwner(meta.owner ?? "");
    setExpires(meta.expires ?? "");
    setUnpublish(meta.on_expiry === "unpublish");
  }

  useEffect(() => {
    setOpen(false);
    setReady(false);
  }, [pageId]);

  // Read when it is opened, not with every page the editor shows.
  useEffect(() => {
    if (!open) return;
    let current = true;
    api
      .adminGetPage(pageId)
      .then((page) => {
        if (!current) return;
        show(page.meta ?? {});
        setReady(true);
      })
      .catch((err) => current && toast.error(err instanceof ApiError ? err.message : t("common.error")));
    return () => {
      current = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, pageId]);

  async function save() {
    setBusy(true);
    try {
      const r = await api.adminSetPageMeta(pageId, {
        description,
        image: image.trim(),
        noindex,
        aliases: names(aliases),
        tags: names(tags),
        status,
        owner,
        expires,
        on_expiry: unpublish ? "unpublish" : "",
      });
      // As stored: names become addresses, blank ones are gone.
      show(r.meta);
      toast.success(t("pageMeta.saved"));
    } catch (err) {
      const refused = err instanceof ApiError && err.message === "review_required";
      toast.error(refused ? t("pageMeta.needsReview") : err instanceof ApiError ? err.message : t("common.error"));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mt-2 text-sm">
      <button
        type="button"
        aria-expanded={open}
        onClick={() => setOpen(!open)}
        className="inline-flex items-center gap-1.5 text-[var(--muted)] hover:text-[var(--ink)]"
      >
        <SlidersHorizontal className="h-4 w-4" />
        {t("pageMeta.open")}
      </button>
      {open && ready && (
        <fieldset disabled={readOnly || busy} className="mt-2 space-y-3 rounded-lg border border-[var(--border)] px-3 py-3">
          <label className="block">
            <span className="mb-1 block text-xs text-[var(--muted)]">{t("pageMeta.tags")}</span>
            <Input value={tags} placeholder={t("pageMeta.tagsHint")} onChange={(e) => setTags(e.target.value)} />
          </label>
          <div className="grid gap-3 sm:grid-cols-2">
            <label className="block">
              <span className="mb-1 block text-xs text-[var(--muted)]">{t("pageMeta.status")}</span>
              <select
                value={status}
                onChange={(e) => setStatus(e.target.value as PageStatus | "")}
                className="h-9 w-full rounded-lg border border-[var(--border)] bg-[var(--surface)] px-3 text-sm"
              >
                <option value="">{t("pageMeta.statusNone")}</option>
                <option value="new">{t("pageStatus.new")}</option>
                <option value="beta">{t("pageStatus.beta")}</option>
                <option value="deprecated">{t("pageStatus.deprecated")}</option>
              </select>
            </label>
            <label className="block">
              <span className="mb-1 block text-xs text-[var(--muted)]">{t("pageMeta.owner")}</span>
              <Input value={owner} maxLength={80} placeholder={t("pageMeta.ownerHint")} onChange={(e) => setOwner(e.target.value)} />
            </label>
            <label className="block">
              <span className="mb-1 block text-xs text-[var(--muted)]">{t("pageMeta.expires")}</span>
              <Input type="date" value={expires} onChange={(e) => setExpires(e.target.value)} />
            </label>
            {expires && (
              <label className="flex items-center gap-2 self-end pb-2">
                <input
                  type="checkbox"
                  checked={unpublish}
                  onChange={(e) => setUnpublish(e.target.checked)}
                  className="h-4 w-4 accent-[var(--accent)]"
                />
                {t("pageMeta.unpublish")}
              </label>
            )}
          </div>
          <label className="block">
            <span className="mb-1 flex justify-between gap-2 text-xs text-[var(--muted)]">
              {t("pageMeta.description")}
              <span>
                {description.length} / {SHOWN}
              </span>
            </span>
            <Textarea
              rows={2}
              maxLength={300}
              value={description}
              placeholder={t("pageMeta.descriptionHint")}
              onChange={(e) => setDescription(e.target.value)}
            />
          </label>
          <label className="block">
            <span className="mb-1 block text-xs text-[var(--muted)]">{t("pageMeta.image")}</span>
            <Input value={image} placeholder="../assets/cover.png" onChange={(e) => setImage(e.target.value)} />
          </label>
          <label className="block">
            <span className="mb-1 block text-xs text-[var(--muted)]">{t("pageMeta.aliases")}</span>
            <Input value={aliases} placeholder={t("pageMeta.aliasesHint")} onChange={(e) => setAliases(e.target.value)} />
          </label>
          <label className="flex items-center gap-2">
            <input
              type="checkbox"
              checked={noindex}
              onChange={(e) => setNoindex(e.target.checked)}
              className="h-4 w-4 accent-[var(--accent)]"
            />
            {t("pageMeta.noindex")}
          </label>
          {!readOnly && (
            <Button size="sm" onClick={() => void save()}>
              {t("pageMeta.save")}
            </Button>
          )}
        </fieldset>
      )}
    </div>
  );
}
