import { useState } from "react";
import { IconTile } from "@/components/IconTile";
import { Button } from "@/components/ui/button";
import { Menu, menuItemClass } from "@/components/ui/menu";
import { Link, useParams } from "react-router-dom";
import { BookA, BookOpen, CloudDownload, Download, FileArchive, FileCode2, FileText, Printer, Sparkles } from "lucide-react";
import { offlineAvailable, saveForOffline, savedAt } from "@/lib/offline";
import { CategoryTiles } from "@/components/CategoryTiles";
import { DocsShell } from "@/components/DocsShell";
import { NotFound } from "@/components/NotFound";
import { ProjectPassword } from "@/components/ProjectPassword";
import { PrivateBadge } from "@/components/PrivateBadge";
import { api } from "@/lib/api";
import { useGlossary } from "@/lib/glossary";
import { topCategories, useProjectNav } from "@/lib/nav";
import { useI18n } from "@/lib/i18n";
import { useContentLang } from "@/lib/lang";
import { useDocPath, useReportProjectVersion } from "@/lib/version";
import { useDocumentTitle } from "@/lib/site";

export function PublicProject() {
  const { projectSlug, version } = useParams<{ projectSlug: string; version: string }>();
  const { t } = useI18n();
  const { lang, path } = useContentLang();
  const docPath = useDocPath();
  // The nav endpoint returns this project plus every category and its
  // published pages, which is a superset of what the tiles need -- so the
  // sidebar costs no extra request here, and the tiles can't disagree with
  // the tree standing next to them.
  const { nav, status } = useProjectNav(projectSlug, lang, version);
  const glossary = useGlossary(projectSlug, lang, version);
  const [offline, setOffline] = useState<{ done: number; total: number } | null>(null);
  const [saved, setSaved] = useState(() => savedAt(projectSlug ?? "", lang, version ?? ""));

  async function keepOffline() {
    if (!projectSlug) return;
    setOffline({ done: 0, total: 0 });
    try {
      await saveForOffline(projectSlug, lang, version ?? "", (done, total) => setOffline({ done, total }));
      setSaved(savedAt(projectSlug, lang, version ?? ""));
    } finally {
      setOffline(null);
    }
  }

  // The project's landing page exists in every version, so the switcher can
  // always stay put here -- `tail` is empty and `available` unused.
  useReportProjectVersion({
    projectSlug: projectSlug ?? "",
    version: version ?? "",
    tail: "",
    info: nav?.versions ?? null,
  });

  useDocumentTitle(nav?.project.name);

  if (status === "locked") return <ProjectPassword projectSlug={projectSlug ?? ""} />;
  if (status === "notfound") return <NotFound />;
  if (status === "failed") return <p className="mx-auto max-w-5xl px-4 py-8 text-[var(--muted)]">{t("common.error")}</p>;
  if (!nav) return <DocsShell nav={null} wide loading />;

  const categories = topCategories(nav);

  return (
    <DocsShell nav={nav} wide>
      <div className="flex flex-wrap items-start gap-4 sm:gap-5">
        <IconTile icon={nav.project.icon} name={nav.project.name} color={nav.project.color} size="lg" />
        <div className="min-w-0 flex-1 basis-60">
          <div className="flex flex-wrap items-center gap-3">
            <h1 className="text-3xl font-bold tracking-tight sm:text-4xl">{nav.project.name}</h1>
            {nav.project.private && <PrivateBadge />}
          </div>
          {nav.project.description && <p className="mt-2 text-lg text-[var(--muted)]">{nav.project.description}</p>}
          <div className="mt-5 flex flex-wrap items-center gap-2">
            <Button asChild variant="outline" size="sm">
              <Link to={path(`/p/${nav.project.slug}/changes`)}>
                <Sparkles className="h-4 w-4" aria-hidden="true" /> {t("changes.link")}
              </Link>
            </Button>
            {glossary.length > 0 && (
              <Button asChild variant="outline" size="sm">
                <Link to={path(`/p/${nav.project.slug}/glossary${version ? `?version=${encodeURIComponent(version)}` : ""}`)}>
                  <BookA className="h-4 w-4" aria-hidden="true" /> {t("glossary.title")}
                </Link>
              </Button>
            )}
            {/* Everything that takes the documentation along, behind one
                button: each is wanted rarely, and by few readers. */}
            <Menu label={t("project.download")} icon={<Download className="h-4 w-4" aria-hidden="true" />}>
              <Link
                to={path(`/p/${nav.project.slug}/print${version ? `?version=${encodeURIComponent(version)}` : ""}`)}
                className={menuItemClass}
              >
                <Printer aria-hidden="true" /> {t("book.link")}
              </Link>
              {/* Plain links: the server answers with the file to save. */}
              <a
                href={api.publicProjectExportUrl(nav.project.slug, "epub", lang, version)}
                title={t("book.epubHint")}
                download
                className={menuItemClass}
              >
                <BookOpen aria-hidden="true" /> {t("book.epub")}
              </a>
              <a
                href={api.publicProjectExportUrl(nav.project.slug, "markdown", lang, version)}
                title={t("book.markdownHint")}
                download
                className={menuItemClass}
              >
                <FileArchive aria-hidden="true" /> {t("book.markdown")}
              </a>
              <a
                href={api.publicProjectExportUrl(nav.project.slug, "word", lang, version)}
                title={t("book.wordHint")}
                download
                className={menuItemClass}
              >
                <FileText aria-hidden="true" /> {t("book.word")}
              </a>
              <a
                href={api.publicProjectExportUrl(nav.project.slug, "html", lang, version)}
                title={t("book.htmlHint")}
                download
                className={menuItemClass}
              >
                <FileCode2 aria-hidden="true" /> {t("book.html")}
              </a>
              {/* Only with a service worker in control (public/sw.js):
                  without one there is nowhere to keep the pages. */}
              {offlineAvailable() && (
                <button
                  type="button"
                  data-keep-open
                  onClick={() => void keepOffline()}
                  disabled={offline !== null}
                  title={t("offline.saveHint")}
                  className={menuItemClass}
                >
                  <CloudDownload aria-hidden="true" />
                  {offline
                    ? t("offline.saving").replace("{done}", String(offline.done)).replace("{total}", String(offline.total || "…"))
                    : t(saved ? "offline.update" : "offline.save")}
                </button>
              )}
              {saved && !offline && (
                <p className="px-2.5 pb-1 pl-9 text-xs text-[var(--muted)]">
                  {t("offline.savedOn").replace("{date}", new Date(saved).toLocaleDateString(lang || undefined))}
                </p>
              )}
            </Menu>
          </div>
        </div>
      </div>

      <h2 className="mt-12 text-xl font-semibold tracking-tight">
        {t("project.categories")}
      </h2>
      {categories.length === 0 && <p className="mt-4 text-[var(--muted)]">{t("project.empty")}</p>}
      <CategoryTiles
        nav={nav}
        categories={categories}
        href={(c) => docPath(nav.project.slug, `/c/${c.slug}`)}
        pageHref={(slug) => docPath(nav.project.slug, `/pages/${slug}`)}
      />
    </DocsShell>
  );
}
