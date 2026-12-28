// The rarer things to do with one page of the list: copy it, take it to
// another project, make a template of it.
import { useEffect, useState, type FormEvent } from "react";
import { toast } from "sonner";
import { Copy, FolderInput, LayoutTemplate, MoreHorizontal } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Menu, menuItemClass } from "@/components/ui/menu";
import { api, ApiError, type Category, type Page, type Project } from "@/lib/api";
import { categoryTree } from "@/lib/categoryTree";
import { useI18n } from "@/lib/i18n";
import type { EditorTarget } from "./PagesPanel";

export function PageRowMenu({
  page,
  title,
  onEdit,
  onChanged,
}: {
  page: Page;
  title: string;
  onEdit: (target: EditorTarget) => void;
  onChanged: () => void;
}) {
  const { t } = useI18n();
  const [dialog, setDialog] = useState<"move" | "template" | null>(null);

  async function duplicate() {
    try {
      const copy = await api.adminDuplicatePage(page.id);
      toast.success(t("pageRow.duplicated").replace("{title}", copy.title));
      onChanged();
      onEdit({ kind: "page", slug: copy.slug, language: copy.language });
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : t("common.error"));
    }
  }

  return (
    <span className="hover-reveal">
      <Menu
        label={t("pageRow.more").replace("{title}", title)}
        hideLabel
        icon={<MoreHorizontal className="h-4 w-4" aria-hidden="true" />}
        variant="ghost"
        size="icon"
        align="right"
        className="w-60"
      >
        <button type="button" className={menuItemClass} onClick={() => void duplicate()}>
          <Copy aria-hidden="true" /> {t("pageRow.duplicate")}
        </button>
        <button type="button" className={menuItemClass} onClick={() => setDialog("move")}>
          <FolderInput aria-hidden="true" /> {t("pageRow.move")}
        </button>
        <button type="button" className={menuItemClass} onClick={() => setDialog("template")}>
          <LayoutTemplate aria-hidden="true" /> {t("pageRow.template")}
        </button>
      </Menu>
      {dialog === "move" && <MoveDialog page={page} title={title} onClose={() => setDialog(null)} onChanged={onChanged} />}
      {dialog === "template" && <TemplateDialog page={page} title={title} onClose={() => setDialog(null)} />}
    </span>
  );
}

const field = "h-10 w-full rounded-lg border border-[var(--border)] bg-[var(--surface)] px-3 text-sm";

function MoveDialog({
  page,
  title,
  onClose,
  onChanged,
}: {
  page: Page;
  title: string;
  onClose: () => void;
  onChanged: () => void;
}) {
  const { t } = useI18n();
  const [projects, setProjects] = useState<Project[] | null>(null);
  const [projectId, setProjectId] = useState(0);
  const [categories, setCategories] = useState<Category[]>([]);
  const [categoryId, setCategoryId] = useState(0);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api
      .adminListProjects()
      .then((r) => {
        const others = r.projects.filter((p) => p.id !== page.project_id);
        setProjects(others);
        setProjectId(others[0]?.id ?? 0);
      })
      .catch(() => setProjects([]));
  }, [page.project_id]);

  useEffect(() => {
    if (!projectId) return;
    let live = true;
    setCategories([]);
    setCategoryId(0);
    api
      .adminListCategories(projectId)
      .then((r) => {
        if (!live) return;
        setCategories(r.categories);
        setCategoryId(r.categories[0]?.id ?? 0);
      })
      .catch(() => {});
    return () => {
      live = false;
    };
  }, [projectId]);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      const moved = await api.adminMovePageTo(page.id, categoryId);
      const links = moved.links_updated ? ` ${t("quality.linksUpdated").replace("{n}", String(moved.links_updated))}` : "";
      toast.success(t(moved.draft ? "pageRow.movedDraft" : "pageRow.moved").replace("{title}", title) + links);
      onClose();
      onChanged();
    } catch (err) {
      const waiting = err instanceof ApiError && err.message === "pending_changes";
      toast.error(waiting ? t("pageRow.movePending") : err instanceof ApiError ? err.message : t("common.error"));
      setBusy(false);
    }
  }

  return (
    <Dialog title={t("pageRow.moveTitle").replace("{title}", title)} description={t("pageRow.moveIntro")} onClose={onClose}>
      {projects?.length === 0 ? (
        <p className="text-[var(--muted)]">{t("pageRow.noOther")}</p>
      ) : (
        <form onSubmit={onSubmit} className="flex flex-col gap-4">
          <label className="flex flex-col gap-1.5 text-sm font-medium">
            {t("newPage.project")}
            <select value={projectId} onChange={(e) => setProjectId(Number(e.target.value))} className={field}>
              {(projects ?? []).map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
          </label>
          <label className="flex flex-col gap-1.5 text-sm font-medium">
            {t("newPage.category")}
            <select value={categoryId} onChange={(e) => setCategoryId(Number(e.target.value))} className={field}>
              {categoryTree(categories).map(({ category, depth }) => (
                <option key={category.id} value={category.id}>
                  {`${"\u00a0\u00a0".repeat(depth)}${category.name}`}
                </option>
              ))}
            </select>
          </label>
          <Buttons busy={busy || !categoryId} label={t("pageRow.moveSubmit")} onClose={onClose} />
        </form>
      )}
    </Dialog>
  );
}

function TemplateDialog({ page, title, onClose }: { page: Page; title: string; onClose: () => void }) {
  const { t } = useI18n();
  const [name, setName] = useState(title);
  const [description, setDescription] = useState("");
  const [busy, setBusy] = useState(false);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      await api.adminSaveTemplate({ name: name.trim(), description: description.trim(), page_id: page.id });
      toast.success(t("pageRow.templateSaved").replace("{title}", name.trim()));
      onClose();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : t("common.error"));
      setBusy(false);
    }
  }

  return (
    <Dialog title={t("pageRow.templateTitle")} description={t("pageRow.templateIntro")} onClose={onClose}>
      <form onSubmit={onSubmit} className="flex flex-col gap-4">
        <label className="flex flex-col gap-1.5 text-sm font-medium">
          {t("pageRow.templateName")}
          <Input required maxLength={80} value={name} onChange={(e) => setName(e.target.value)} />
        </label>
        <label className="flex flex-col gap-1.5 text-sm font-medium">
          {t("pageRow.templateDescription")}
          <Input maxLength={200} value={description} onChange={(e) => setDescription(e.target.value)} />
        </label>
        <Buttons busy={busy || !name.trim()} label={t("pageRow.templateSubmit")} onClose={onClose} />
      </form>
    </Dialog>
  );
}

function Buttons({ busy, label, onClose }: { busy: boolean; label: string; onClose: () => void }) {
  const { t } = useI18n();
  return (
    <div className="mt-1 flex justify-end gap-2">
      <Button type="button" variant="ghost" onClick={onClose}>
        {t("common.cancel")}
      </Button>
      <Button type="submit" disabled={busy}>
        {label}
      </Button>
    </div>
  );
}
