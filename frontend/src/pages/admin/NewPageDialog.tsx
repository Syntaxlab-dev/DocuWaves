import { useEffect, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { api, ApiError, type Category, type Project } from "@/lib/api";
import { categoryTree } from "@/lib/categoryTree";
import { useI18n } from "@/lib/i18n";
import { readStored, writeStored } from "@/lib/theme";

const LAST_PLACE = "docuwaves-new-page-place";
const NEW_CATEGORY = "new";

export interface NewPageStart {
  title: string;
  body?: string;
  projectSlug?: string;
  categoryId?: number;
}

/** Where the last page went, for the next one: whoever writes five pages in
 *  a row writes them into the same category. */
function lastPlace(): { project?: string; category?: string } {
  try {
    const place = JSON.parse(readStored(LAST_PLACE) ?? "{}");
    return place && typeof place === "object" ? place : {};
  } catch {
    return {};
  }
}

/**
 * A new page from anywhere in the admin: title, project, category, go. The
 * way through the tree (project, category, then the button above its list)
 * still works; this is for whoever has a page in mind and not a place.
 */
export function NewPageDialog({
  start,
  projects,
  onClose,
  onCreate,
}: {
  start: NewPageStart;
  /** Those this account may write in and that are written here at all. */
  projects: Project[];
  onClose: () => void;
  onCreate: (page: { title: string; body?: string; project: Project; categoryId: number }) => void;
}) {
  const { t } = useI18n();
  const [title, setTitle] = useState(start.title);
  const [projectSlug, setProjectSlug] = useState(() => {
    const wanted = [start.projectSlug, lastPlace().project].find((slug) => projects.some((p) => p.slug === slug));
    return wanted ?? projects[0]?.slug ?? "";
  });
  const project = projects.find((p) => p.slug === projectSlug);
  const projectId = project?.id;
  const [categories, setCategories] = useState<Category[] | null>(null);
  const [category, setCategory] = useState("");
  const [categoryName, setCategoryName] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (projectId === undefined) return;
    let live = true;
    setCategories(null);
    api
      .adminListCategories(projectId)
      .then((r) => {
        if (!live) return;
        setCategories(r.categories);
        const wanted =
          r.categories.find((c) => c.id === start.categoryId) ??
          r.categories.find((c) => c.slug === lastPlace().category) ??
          r.categories[0];
        setCategory(wanted ? String(wanted.id) : NEW_CATEGORY);
      })
      .catch((err) => live && toast.error(err instanceof ApiError ? err.message : t("common.error")));
    return () => {
      live = false;
    };
  }, [projectId, start.categoryId, t]);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (!project || !categories) return;
    setBusy(true);
    try {
      let categoryId = Number(category);
      let slug = categories.find((c) => c.id === categoryId)?.slug;
      if (category === NEW_CATEGORY) {
        const created = await api.adminCreateCategory(project.id, {
          name: categoryName.trim(),
          name_i18n: {},
          icon: "",
          image: "",
          parent: "",
        });
        categoryId = created.id;
        slug = created.slug;
      }
      writeStored(LAST_PLACE, JSON.stringify({ project: project.slug, category: slug }));
      onCreate({ title: title.trim(), body: start.body, project, categoryId });
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : t("common.error"));
      setBusy(false);
    }
  }

  const field = "h-10 w-full rounded-lg border border-[var(--border)] bg-[var(--surface)] px-3 text-sm";
  if (projects.length === 0) {
    return (
      <Dialog title={t("newPage.title")} onClose={onClose}>
        <p className="text-[var(--muted)]">{t("newPage.noProject")}</p>
        <Button asChild className="mt-5">
          <Link to="/admin/content" onClick={onClose}>
            {t("dash.createProject")}
          </Link>
        </Button>
      </Dialog>
    );
  }
  return (
    <Dialog title={t("newPage.title")} description={t("newPage.intro")} onClose={onClose}>
      <form onSubmit={onSubmit} className="flex flex-col gap-4">
        <label className="flex flex-col gap-1.5 text-sm font-medium">
          {t("newPage.name")}
          <Input autoFocus required value={title} onChange={(e) => setTitle(e.target.value)} className="h-11 text-base" />
        </label>
        <div className="grid gap-4 sm:grid-cols-2">
          {projects.length > 1 && (
            <label className="flex flex-col gap-1.5 text-sm font-medium">
              {t("newPage.project")}
              <select value={projectSlug} onChange={(e) => setProjectSlug(e.target.value)} className={field}>
                {projects.map((p) => (
                  <option key={p.id} value={p.slug}>
                    {p.name}
                  </option>
                ))}
              </select>
            </label>
          )}
          <label className={`flex flex-col gap-1.5 text-sm font-medium ${projects.length > 1 ? "" : "sm:col-span-2"}`}>
            {t("newPage.category")}
            <select
              value={category}
              disabled={!categories}
              onChange={(e) => setCategory(e.target.value)}
              className={field}
            >
              {categoryTree(categories ?? []).map(({ category: c, depth }) => (
                <option key={c.id} value={c.id}>
                  {`${"\u00a0\u00a0".repeat(depth)}${c.name}`}
                </option>
              ))}
              <option value={NEW_CATEGORY}>{t("newPage.newCategory")}</option>
            </select>
          </label>
        </div>
        {category === NEW_CATEGORY && (
          <label className="flex flex-col gap-1.5 text-sm font-medium">
            {t("newPage.categoryName")}
            <Input required value={categoryName} onChange={(e) => setCategoryName(e.target.value)} />
          </label>
        )}
        <div className="mt-1 flex justify-end gap-2">
          <Button type="button" variant="ghost" onClick={onClose}>
            {t("common.cancel")}
          </Button>
          <Button type="submit" disabled={busy || !categories || !title.trim()}>
            {t("newPage.submit")}
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
