import { useMemo } from "react";
import { Breadcrumb } from "@/components/Breadcrumb";
import { IconTile } from "@/components/IconTile";
import { Link, useParams } from "react-router-dom";
import { ChevronRight, FileText, Printer } from "lucide-react";
import { DocsShell } from "@/components/DocsShell";
import { ProjectPassword } from "@/components/ProjectPassword";
import { NotFound } from "@/components/NotFound";
import { categoryAncestors, subcategories, useProjectNav, visibleCategories } from "@/lib/nav";
import { CategoryTiles } from "@/components/CategoryTiles";
import { FallbackBadge } from "@/components/FallbackBadge";
import { FeedLink } from "@/components/FeedLink";
import { useI18n } from "@/lib/i18n";
import { useContentLang } from "@/lib/lang";
import { useDocPath, useReportProjectVersion } from "@/lib/version";
import { useDocumentTitle } from "@/lib/site";

export function PublicCategory() {
  const { projectSlug, categorySlug, version } = useParams<{
    projectSlug: string;
    categorySlug: string;
    version: string;
  }>();
  const { t } = useI18n();
  const { lang, path } = useContentLang();
  const docPath = useDocPath();
  const { nav, status } = useProjectNav(projectSlug, lang, version);

  // A category with nothing published in it is 404 here for the same reason
  // it isn't a tile on the project page: it exists in the content repo, but
  // there is nothing behind it a visitor is allowed to read. Resolved before
  // the early returns below so the title hook can sit above them too.
  const category = nav ? visibleCategories(nav).find((c) => c.slug === categorySlug) : undefined;

  // Which versions this category exists in rides along on the nav response
  // (available_versions), so the switcher knows whether it can stay on this
  // category without a second request and without finding out by 404.
  //
  // Memoized, and that is load-bearing rather than an optimization: the
  // reporting hook has this object in an effect's dependency list, so a
  // fresh identity on every render would report, re-render, and report
  // again without end.
  const versionInfo = useMemo(
    () => (nav?.versions ? { ...nav.versions, available: category?.available_versions ?? null } : null),
    [nav?.versions, category?.available_versions],
  );
  useReportProjectVersion({
    projectSlug: projectSlug ?? "",
    version: version ?? "",
    tail: categorySlug ? `/c/${categorySlug}` : "",
    info: versionInfo,
  });

  useDocumentTitle(category?.name);

  if (status === "locked") return <ProjectPassword projectSlug={projectSlug ?? ""} />;
  if (status === "notfound") return <NotFound />;
  if (status === "failed") return <p className="mx-auto max-w-5xl px-4 py-8 text-[var(--muted)]">{t("common.error")}</p>;
  if (!nav) return <DocsShell nav={null} wide loading />;
  if (!category) return <NotFound />;

  const parents = categoryAncestors(nav, category.slug);
  const children = subcategories(nav, category.slug);

  return (
    <DocsShell nav={nav} activeCategorySlug={category.slug} wide>
      {/* The way back up: the project, then every section this one sits
          in, so a reader deep in a nested section is never one "back" link
          away from losing their place. */}
      <Breadcrumb
        items={[
          { label: nav.project.name, to: docPath(nav.project.slug, "") },
          ...parents.map((p) => ({ label: p.name, to: docPath(nav.project.slug, `/c/${p.slug}`) })),
        ]}
      />
      <div className="mt-4 flex items-center gap-4">
        <IconTile icon={category.icon} name={category.name} color={nav.project.color} />
        <h1 className="text-3xl font-bold tracking-tight sm:text-4xl">{category.name}</h1>
      </div>
      <div className="mt-4 flex flex-wrap items-center gap-x-5 gap-y-2 text-sm">
        <Link
          to={path(
            `/p/${nav.project.slug}/print?category=${encodeURIComponent(category.slug)}` +
              (version ? `&version=${encodeURIComponent(version)}` : ""),
          )}
          className="inline-flex items-center gap-1.5 text-[var(--muted)] hover:text-[var(--accent)]"
        >
          <Printer className="h-3.5 w-3.5" aria-hidden="true" />
          {t("book.linkCategory")}
        </Link>
        {/* Feeds follow the version a reader lands on, and a private project
            has none (feed readers never sign in). */}
        {!version && !nav.project.private && (
          <FeedLink path={`/p/${encodeURIComponent(nav.project.slug)}/c/${encodeURIComponent(category.slug)}`} />
        )}
      </div>

      {children.length > 0 && (
        <CategoryTiles
          nav={nav}
          categories={children}
          href={(c) => docPath(nav.project.slug, `/c/${c.slug}`)}
          pageHref={(slug) => docPath(nav.project.slug, `/pages/${slug}`)}
        />
      )}

      {category.pages.length > 0 && (
        <ul className="mt-8 divide-y divide-[var(--border)] overflow-hidden rounded-2xl border border-[var(--border)] bg-[var(--surface)]">
          {category.pages.map((p) => (
            <li key={p.id}>
              <Link
                to={docPath(nav.project.slug, `/pages/${p.slug}`)}
                className="group flex items-center gap-3 px-5 py-3.5 font-medium hover:bg-[var(--surface-2)]"
              >
                <FileText className="h-4 w-4 shrink-0 text-[var(--muted)]" aria-hidden="true" />
                <span className="min-w-0 flex-1 truncate">
                  {p.title}
                  {p.fallback && <FallbackBadge language={p.language ?? ""} />}
                </span>
                <ChevronRight className="h-4 w-4 shrink-0 text-[var(--muted)] transition-transform group-hover:translate-x-0.5" aria-hidden="true" />
              </Link>
            </li>
          ))}
        </ul>
      )}
    </DocsShell>
  );
}
