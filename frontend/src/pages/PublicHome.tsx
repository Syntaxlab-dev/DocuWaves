import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ArrowRight, Search } from "lucide-react";
import { api, type ChangelogEntry, type Project } from "@/lib/api";
import { formatIsoDate } from "@/lib/dates";
import { useReaderHistory, type ReadEntry } from "@/lib/readerHistory";
import { IconTile } from "@/components/IconTile";
import { SkeletonLines } from "@/components/Skeleton";
import { Waves } from "@/components/Waves";
import { CoverImage } from "@/components/CoverImage";
import { PrivateBadge } from "@/components/PrivateBadge";
import { useI18n } from "@/lib/i18n";
import { useContentLang } from "@/lib/lang";
import { topCategories, useProjectNav } from "@/lib/nav";
import { BookmarkTransfer } from "@/components/BookmarkTransfer";
import { CategoryTiles } from "@/components/CategoryTiles";
import { siteText, useDocumentTitle, useSite } from "@/lib/site";

/** How many changes the home page names; the rest are one click away. */
const RECENT_COUNT = 5;

export function PublicHome() {
  const { t, lang: uiLang } = useI18n();
  const { site } = useSite();
  const { lang, path } = useContentLang();
  const navigate = useNavigate();
  const [projects, setProjects] = useState<Project[] | null>(null);
  const [recent, setRecent] = useState<ChangelogEntry[]>([]);
  const [q, setQ] = useState("");
  const { history, bookmarks } = useReaderHistory();

  // No page title of its own -- the home page IS the site.
  useDocumentTitle();

  useEffect(() => {
    // Project names/descriptions come back in the reader's language, so a
    // language switch has to refetch rather than reuse the cached list.
    api.publicListProjects(lang).then((r) => setProjects(r.projects));
    // The same list as /changes, its newest few. Quietly absent when it
    // can't be had: it is a pointer, not the page's content.
    api
      .changelog(lang)
      .then((r) => setRecent(r.entries.slice(0, RECENT_COUNT)))
      .catch(() => setRecent([]));
  }, [lang]);

  function onSearch(e: FormEvent) {
    e.preventDefault();
    if (q.trim()) navigate(path(`/search?q=${encodeURIComponent(q.trim())}`));
  }

  // An instance documenting ONE thing -- which is most of them -- had a home
  // page whose entire content was a single tile in a three-column grid, and
  // a click to get past it. It shows that project's categories instead, so
  // the first screen is the documentation rather than a lobby. The hook is
  // called unconditionally with an undefined slug until there is one; it
  // fetches nothing in that state.
  const soleProject = projects && projects.length === 1 ? projects[0] : null;
  const { nav } = useProjectNav(soleProject?.slug, lang);
  const soleCategories =
    soleProject && nav && nav.project.slug === soleProject.slug ? topCategories(nav) : null;
  // A project with no categories yet falls back to the tile: the alternative
  // is a heading with nothing under it, which is emptier than what we set
  // out to fix.
  const showCategories = soleCategories !== null && soleCategories.length > 0;

  // The configured tagline is what this instance is FOR; the generic "choose
  // a project" line stands in until someone writes one -- but only where
  // there IS a project to choose. Showing the sole project's categories
  // instead, that sentence describes a choice the page no longer offers, so
  // the project's own description stands in, and nothing at all if it has
  // none. A missing subtitle is better than a wrong one.
  const subtitle =
    siteText(site, "tagline", lang) || (showCategories ? soleProject?.description || "" : t("home.subtitle"));

  // The sole project's cover, when it has one, is the home page's banner:
  // it is the picture somebody already chose for exactly this documentation.
  const cover = showCategories ? soleProject?.image_url : null;

  return (
    <div className="view-enter">
      {/* The first screen asks the one question most visitors arrived with
          -- "where is the bit about X?" -- with a field big enough to be
          the obvious first move, instead of a heading and a link. */}
      <header className="home-hero relative isolate overflow-hidden px-5 pt-16 pb-32 text-center sm:pt-24 sm:pb-44">
        {cover && (
          <img
            src={cover}
            alt=""
            className="absolute inset-0 -z-10 h-full w-full object-cover opacity-15"
            onError={(e) => (e.currentTarget.style.display = "none")}
          />
        )}
        <h1 className="mx-auto max-w-4xl text-4xl font-bold tracking-tight sm:text-6xl">{siteText(site, "name", lang)}</h1>
        {subtitle && <p className="mx-auto mt-4 max-w-2xl text-lg text-[var(--deep-muted)] sm:text-xl">{subtitle}</p>}
        <form onSubmit={onSearch} role="search" className="mx-auto mt-9 max-w-2xl">
          <div className="relative">
            <Search
              className="pointer-events-none absolute left-5 top-1/2 h-5 w-5 -translate-y-1/2 text-[var(--muted)]"
              aria-hidden="true"
            />
            <input
              type="search"
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder={t("home.searchPlaceholder")}
              aria-label={t("home.searchPlaceholder")}
              className="h-15 w-full rounded-full border-2 border-transparent bg-[var(--surface)] pr-5 pl-13 text-lg text-[var(--ink)] shadow-[var(--shadow-pop)] outline-none placeholder:text-[var(--muted)] focus:border-[var(--deep-accent)]"
            />
          </div>
        </form>
        <Waves className="absolute inset-x-0 bottom-0 -z-10 h-28 w-full sm:h-36" />
      </header>

      <div className="mx-auto max-w-6xl px-4 pt-6 pb-20 sm:px-6">
      {projects === null && <SkeletonLines rows={3} label={t("common.loading")} />}
      {projects !== null && projects.length === 0 && (
        <p className="py-10 text-center text-lg text-[var(--muted)]">{t("home.empty")}</p>
      )}

      {projects !== null && projects.length > 0 && (
        <h2 className="text-xl font-semibold tracking-tight">
          {showCategories ? t("project.categories") : t("home.title")}
        </h2>
      )}

      {soleProject && nav && soleCategories && soleCategories.length > 0 && (
        // Same tiles as the project page's, deliberately -- this is the
        // same list, reached from one level up.
        <CategoryTiles
          nav={nav}
          categories={soleCategories}
          href={(c) => path(`/p/${soleProject.slug}/c/${c.slug}`)}
          pageHref={(slug) => path(`/p/${soleProject.slug}/pages/${slug}`)}
        />
      )}

      {!showCategories && (
        <div className={`mt-5 grid gap-5 sm:grid-cols-2${(projects?.length ?? 0) > 4 || projects?.length === 3 ? " lg:grid-cols-3" : ""}`}>
          {projects?.map((p) => (
            <Link
              key={p.id}
              to={path(`/p/${p.slug}`)}
              className="lift group flex h-full flex-col overflow-hidden rounded-2xl border border-[var(--border)] bg-[var(--surface)]"
            >
              <CoverImage url={p.image_url} />
              <span className="flex flex-1 items-start gap-4 p-5 sm:p-6">
                <IconTile icon={p.icon} name={p.name} color={p.color} size="lg" />
                <span className="min-w-0 flex-1">
                  <span className="flex items-center gap-2">
                    <span className="text-lg font-semibold group-hover:text-[var(--accent)]">{p.name}</span>
                    {p.private && <PrivateBadge compact />}
                  </span>
                  {p.description && <span className="mt-1 block text-[var(--muted)]">{p.description}</span>}
                </span>
                <ArrowRight
                  className="mt-1 h-5 w-5 shrink-0 text-[var(--muted)] transition-transform group-hover:translate-x-1 group-hover:text-[var(--accent)]"
                  aria-hidden="true"
                />
              </span>
            </Link>
          ))}
        </div>
      )}

      {/* This reader's own trail, from this browser: nothing on a first
          visit, and nothing anybody else ever sees. */}
      {(bookmarks.length > 0 || history.length > 0) && (
        <div className="mt-12 grid gap-6 sm:grid-cols-2">
          {bookmarks.length > 0 && <ReadList title={t("reader.bookmarks")} entries={bookmarks} actions={<BookmarkTransfer />} />}
          {history.length > 0 && <ReadList title={t("reader.recent")} entries={history.slice(0, 5)} />}
        </div>
      )}

      {recent.length > 0 && (
        <section className="mt-12">
          <div className="flex items-baseline justify-between gap-3">
            <h2 className="text-lg font-semibold tracking-tight">{t("home.recent")}</h2>
            <Link to={path("/changes")} className="text-sm text-[var(--accent)] hover:underline">
              {t("home.allChanges")} →
            </Link>
          </div>
          <ul className="mt-3 divide-y divide-[var(--border)] overflow-hidden rounded-2xl border border-[var(--border)] bg-[var(--surface)]">
            {recent.map((entry) => (
              <li key={`${entry.project_slug}/${entry.page_slug}/${entry.language}`}>
                <Link
                  to={path(`/p/${entry.project_slug}/pages/${entry.page_slug}`)}
                  className="flex flex-wrap items-baseline gap-x-3 gap-y-0.5 px-5 py-3.5 hover:bg-[var(--surface-2)]"
                >
                  <span className="font-medium">{entry.title}</span>
                  <span className="text-xs text-[var(--muted)]">
                    {soleProject ? entry.category_name : `${entry.project_name} › ${entry.category_name}`}
                  </span>
                  <time dateTime={entry.date} className="ml-auto text-xs text-[var(--muted)]">
                    {formatIsoDate(entry.date, uiLang)}
                  </time>
                </Link>
              </li>
            ))}
          </ul>
        </section>
      )}
      </div>
    </div>
  );
}

/** The first few, and the rest on request: a list kept for later must not
 *  hide what was put on it. */
function ReadList({ title, entries, actions }: { title: string; entries: ReadEntry[]; actions?: ReactNode }) {
  const { t } = useI18n();
  const [all, setAll] = useState(false);
  return (
    <section>
      <div className="flex min-h-9 items-center justify-between gap-3">
        <h2 className="text-lg font-semibold tracking-tight">{title}</h2>
        {actions}
      </div>
      <ul className="mt-2 space-y-1">
        {entries.slice(0, all ? undefined : 5).map((entry) => (
          <li key={entry.path}>
            <Link to={entry.path} className="group -mx-3 block rounded-lg px-3 py-2 hover:bg-[var(--surface-2)]">
              <span className="block truncate font-medium group-hover:text-[var(--accent)]">{entry.title}</span>
              <span className="block truncate text-xs text-[var(--muted)]">{entry.context}</span>
            </Link>
          </li>
        ))}
      </ul>
      {!all && entries.length > 5 && (
        <button type="button" onClick={() => setAll(true)} className="mt-1 text-sm text-[var(--accent)] hover:underline">
          {t("bookmarks.all").replace("{n}", String(entries.length))}
        </button>
      )}
    </section>
  );
}
