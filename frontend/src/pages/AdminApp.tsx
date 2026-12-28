import { useCallback, useEffect, useRef, useState } from "react";
import { contentPath, parseContentPath } from "@/pages/admin/contentPath";
import { Link, useLocation, useNavigate, useNavigationType } from "react-router-dom";
import { toast } from "sonner";
import { ChevronRight, FilePlus2, Menu, Plus, Search, X } from "lucide-react";
import { EntityIcon } from "@/components/EntityIcon";
import { Button } from "@/components/ui/button";
import { PageHeader } from "@/components/ui/page-header";
import { AdminInsightsCard } from "@/components/AdminInsightsCard";
import { AdminDiagnosticsCard } from "@/components/AdminDiagnosticsCard";
import { MaintenanceNotice } from "@/components/Maintenance";
import { PageViewsCard } from "@/components/PageViewsCard";
import { SessionsCard } from "@/components/SessionsCard";
import { WebhooksCard } from "@/components/WebhooksCard";
import { UpdateNotice } from "@/components/UpdateNotice";
import { AdminUsersCard } from "@/components/AdminUsersCard";
import { ActivityCard } from "@/components/ActivityCard";
import { AdminLogCard } from "@/components/AdminLogCard";
import { TwoFactorCard } from "@/components/TwoFactorCard";
import { NotificationsCard } from "@/components/NotificationsCard";
import { CalendarCard } from "@/components/CalendarCard";
import { TrashCard } from "@/components/TrashCard";
import { SnippetsCard } from "@/components/SnippetsCard";
import { ReplaceCard } from "@/components/ReplaceCard";
import { QualityCard } from "@/components/QualityCard";
import { SearchSettingsCard } from "@/components/SearchSettingsCard";
import { SearchStatsCard } from "@/components/SearchStatsCard";
import { RedirectsCard } from "@/components/RedirectsCard";
import { ImportCard } from "@/components/ImportCard";
import { SyncBanner } from "@/components/SyncBanner";
import { ReviewQueueCard } from "@/components/ReviewWorkflow";
import {
  api,
  ApiError,
  type AdminVersions,
  type Category,
  type ContentRepoStatus,
  type Page,
  type Project,
} from "@/lib/api";
import { useAuth, usePermissions } from "@/lib/auth";
import { useI18n } from "@/lib/i18n";
import { logoForTheme, useDocumentTitle, useSite } from "@/lib/site";
import { applyTheme, getPreferredTheme } from "@/lib/theme";
import { needsAttention, RepoStatusBar } from "./admin/RepoStatus";
import { AccountCard } from "./admin/AccountCard";
import { ApiTokensCard } from "./admin/ApiTokensCard";
import { BrandingCard } from "./admin/BrandingCard";
import { VersionsBar, FrozenNotice, VersionsCard } from "./admin/Versions";
import { ProjectsPanel } from "./admin/ProjectsPanel";
import { CategoriesPanel } from "./admin/CategoriesPanel";
import { type EditorTarget, PagesPanel } from "./admin/PagesPanel";
import { PageEditor } from "./admin/PageEditor";
import { AdminSidebar } from "./admin/AdminSidebar";
import { panelFromPath } from "./admin/areas";
import { CommandPalette, useCommandPaletteShortcut } from "./admin/CommandPalette";
import { NewPageDialog, type NewPageStart } from "./admin/NewPageDialog";
import { SettingsHome } from "./admin/SettingsHome";
import { Dashboard, type OpenTarget } from "./admin/Dashboard";

/** Waits for the site's branding: the editor's address leaves the language
 *  out on a single-language site, and opening it before the languages are
 *  known asked the server for one it doesn't have -- an empty editor where
 *  the page's text should have been. */
export function AdminApp() {
  const { ready } = useSite();
  return ready ? <AdminShell /> : null;
}

function AdminShell() {
  const { t } = useI18n();
  const { refresh } = useAuth();
  const { site } = useSite();
  const [isDark, setIsDark] = useState(getPreferredTheme() === "dark");

  useDocumentTitle(t("nav.admin"));

  const [projects, setProjects] = useState<Project[]>([]);
  const [selectedProject, setSelectedProject] = useState<Project | null>(null);
  const [categories, setCategories] = useState<Category[]>([]);
  const [selectedCategory, setSelectedCategory] = useState<Category | null>(null);
  // Every language variant as its own row (the admin list endpoint does not
  // collapse them) -- PagesPanel groups them by slug for display.
  const [pages, setPages] = useState<Page[]>([]);
  /** Which category `pages` belongs to: until it matches the selected one,
   *  the list shows placeholders instead of the previous category's pages. */
  const [pagesFor, setPagesFor] = useState<number | null>(null);
  const [editing, setEditing] = useState<EditorTarget | null>(null);
  // The admin's areas (Branding, Accounts, Insights, ...): ONE at a time,
  // shown in place of the content, each at its own address under /admin/
  // (areas.ts). Escape goes back to /admin.
  const location = useLocation();
  const navigate = useNavigate();
  const panel = panelFromPath(location.pathname);
  // /admin is the dashboard, /admin/content the projects and the editor.
  // The content stays mounted (hidden) everywhere else, so an open editor
  // and its unsaved text survive a look at any other area.
  const isContent = location.pathname.replace(/\/+$/, "").startsWith("/admin/content");
  const showDashboard = panel === null && !isContent;
  const toContent = () => {
    if (!isContent) navigate("/admin/content");
  };
  const showAccount = panel === "account";
  const showBranding = panel === "branding";
  const showActivity = panel === "activity";
  const showLog = panel === "log";
  const showInsights = panel === "insights";
  const showTokens = panel === "tokens";
  const showDiagnostics = panel === "diagnostics";
  const showUsers = panel === "users";
  // The approval queue (services/page_review.py): its count in the nav,
  // re-read after every save so it never claims work that was just done.
  const showReviews = panel === "reviews";
  const showImport = panel === "import";
  const [paletteOpen, setPaletteOpen] = useState(false);
  const openPalette = useCallback(() => setPaletteOpen(true), []);
  useCommandPaletteShortcut(openPalette);
  useEffect(() => {
    if (!panel) return;
    window.scrollTo({ top: 0 });
    const onKey = (event: globalThis.KeyboardEvent) => {
      // Escape closing a window over the area must not close the area too.
      if (event.defaultPrevented || document.querySelector('[aria-modal="true"], dialog[open]')) return;
      if (event.key === "Escape") navigate("/admin");
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [panel, navigate]);
  // The selection lives in the address too, so a reload, a bookmark or a
  // link sent to a colleague opens the same place:
  //   /admin/content/<project>/<category>?page=<slug>&lang=<code>
  // Read once on arrival (`restore`, consumed as the lists load), and
  // written back whenever the selection moves, one history entry per step,
  // so Back and Forward walk through what was opened.
  const restore = useRef(isContent ? parseContentPath(location.pathname, location.search) : null);
  // The selected project's documentation versions, and which one is shown
  // (explained where they are loaded, below).
  const [versions, setVersions] = useState<AdminVersions | null>(null);
  const [viewing, setViewing] = useState("");
  const navigationType = useNavigationType();
  useEffect(() => {
    if (!isContent) return;
    if (restore.current && restore.current.project) return; // still arriving
    const target = contentPath(selectedProject?.slug, selectedCategory?.slug, editing);
    const here = location.pathname.replace(/\/+$/, "") + location.search;
    if (target === here) return;
    navigate(target);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isContent, selectedProject, selectedCategory, editing]);

  // Every Back and Forward, counted. The router's location alone can miss
  // one: a click that moves the selection pushes a new address, and a Back
  // a few milliseconds later can land before React has rendered that push.
  // Both updates then render as one, the address the router reports is the
  // one it had before the click, and an effect keyed on it never runs --
  // the selection stayed on the parent while the address showed the child
  // (seen in CI: no state change and no request after the Back).
  const [pops, setPops] = useState(0);
  useEffect(() => {
    const onPop = () => setPops((n) => n + 1);
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, []);

  // The address moved without the selection (Back, Forward, the nav link):
  // the selection follows it. The bare /admin/content of the nav link is the
  // exception -- it means "the content", so the current selection is kept and
  // the address completed in place.
  useEffect(() => {
    if (!isContent) return;
    const here = location.pathname.replace(/\/+$/, "") + location.search;
    const target = contentPath(selectedProject?.slug, selectedCategory?.slug, editing);
    if (here === target || projects.length === 0) return;
    if (here === "/admin/content") {
      navigate(target, { replace: true });
      return;
    }
    // Only Back and Forward. A move this component made itself is a PUSH,
    // and several can be in flight at once (a save turns "new page" into the
    // page's own address): reacting to an older one of those would undo
    // the newer selection.
    if (navigationType !== "POP") return;
    const want = parseContentPath(location.pathname, location.search);
    const project = want && projects.find((p) => p.slug === want.project);
    if (!want || !project) return;
    if (project.id !== selectedProject?.id) {
      restore.current = want;
      setEditing(null);
      setSelectedCategory(null);
      setSelectedProject(project);
      return;
    }
    const category = categories.find((c) => c.slug === want.category) ?? null;
    if (want.category && !category && selectedProject && versions) {
      // Not in the list this render holds (it may be reloading): ask for it
      // again and let the answer pick the category up, as on arrival.
      restore.current = want;
      loadCategories(selectedProject.id, viewing);
      return;
    }
    setSelectedCategory(category);
    setEditing(
      category && want.page ? { kind: "page", slug: want.page, language: knownLanguage(want.lang) } : null,
    );
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [location.pathname, location.search, pops]);
  const [reviewCount, setReviewCount] = useState(0);
  const [reviewsKey, setReviewsKey] = useState(0);
  /** A queue entry being opened: the project, then the category, then the
   *  editor -- each waits for the list it needs to have loaded. */
  const [opening, setOpening] = useState<OpenTarget | null>(null);
  const [repoStatus, setRepoStatus] = useState<ContentRepoStatus | null>(null);
  const [syncing, setSyncing] = useState(false);
  // The selected project's documentation versions, and which one the panels
  // below are showing. `viewing` is the WRITABLE version by default -- the
  // one the editor writes to, and the project directory itself while the
  // project has no versions at all, where every panel behaves exactly as it
  // did before versions existed.
  const [showVersions, setShowVersions] = useState(false);
  const [showSnippets, setShowSnippets] = useState(false);
  const [showReplace, setShowReplace] = useState(false);
  // Read-only: a frozen version is a snapshot of a release. Every control
  // that writes is hidden while one is being viewed, and the API refuses
  // the write anyway (see the backend's content_versions.ensure_writable) --
  // this is the half that stops someone reaching for a button that would
  // then fail.
  const frozen = Boolean(versions && viewing && viewing !== versions.writable);
  const { canWrite, isAdmin, canWriteProject, canWriteSomewhere } = usePermissions();
  // Writes inside the open project follow its permission, which can differ
  // from the account's role (permissions per project).
  const canWriteHere = canWriteProject(selectedProject?.slug);
  // A frozen version and a read-only account are the same thing to every
  // panel below: browse it, don't change it. One flag rather than two, so
  // no panel can end up honouring one and not the other.
  const readOnly = frozen || !canWriteHere;
  // Docs-as-code: the pages and categories come from a code repository and
  // are changed there (backend services/docs_sync.py). Snippets, versions
  // and images are not the sync's, so only these panels follow it.
  const synced = Boolean(selectedProject?.source);
  const contentReadOnly = readOnly || synced;

  useEffect(() => {
    api
      .adminReviewQueue()
      .then((r) => setReviewCount(r.count))
      .catch(() => setReviewCount(0));
  }, [reviewsKey]);
  const refreshReviews = () => setReviewsKey((k) => k + 1);

  /** A page opened from elsewhere (the approvals, the dashboard): its
   *  project, then its category, then the editor. */
  function openReview(entry: OpenTarget) {
    const project = projects.find((p) => p.slug === entry.project_slug);
    if (!project) return;
    toContent();
    setOpening(entry);
    setEditing(null);
    if (selectedProject?.id === project.id) {
      // Same project: the categories are already there (or on their way).
      const category = categories.find((c) => c.id === entry.category_id);
      if (category) {
        setSelectedCategory(category);
        setEditing({ kind: "page", slug: entry.slug, language: entry.language });
        setOpening(null);
      }
    } else {
      setSelectedProject(project);
      setSelectedCategory(null);
    }
  }

  useEffect(() => {
    if (!opening) return;
    const category = categories.find((c) => c.id === opening.category_id);
    if (!category) return;
    setSelectedCategory(category);
    setEditing({ kind: "page", slug: opening.slug, language: opening.language });
    setOpening(null);
  }, [categories, opening]);

  /** The "new page" window, or null. Also how a gap from the radar becomes
   *  a page: the search words arrive as its title, and where it belongs is
   *  the author's choice -- the radar knows what readers looked for, not
   *  that. */
  const [starting, setStarting] = useState<NewPageStart | null>(null);
  const writable = projects.filter((p) => !p.source && canWriteProject(p.slug));
  const startPage = (title = "") =>
    setStarting({ title, projectSlug: selectedProject?.slug, categoryId: selectedCategory?.id });
  function startPageFromGap(title: string, projectSlug: string, body?: string) {
    setStarting({ title: title.charAt(0).toUpperCase() + title.slice(1), projectSlug, body });
  }
  /** Chosen in that window: opened once the project's categories (one of
   *  them possibly just created) have loaded. */
  const [newPage, setNewPage] = useState<{ title: string; body?: string; categoryId: number } | null>(null);
  function createPage({ title, body, project, categoryId }: { title: string; body?: string; project: Project; categoryId: number }) {
    setStarting(null);
    toContent();
    setEditing(null);
    setSelectedCategory(null);
    setNewPage({ title, body, categoryId });
    if (project.id !== selectedProject?.id) setSelectedProject(project);
    else {
      // A frozen version may be on screen; new pages go into the working one.
      const target = versions?.writable ?? viewing;
      if (viewing !== target) setViewing(target);
      else loadCategories(project.id, target);
    }
  }
  useEffect(() => {
    if (!newPage) return;
    const category = categories.find((c) => c.id === newPage.categoryId);
    if (!category) return;
    setSelectedCategory(category);
    setEditing({ kind: "new", title: newPage.title, body: newPage.body });
    setNewPage(null);
  }, [newPage, categories]);

  function loadRepoStatus() {
    api.contentRepoStatus().then(setRepoStatus);
  }
  useEffect(loadRepoStatus, []);

  async function onSyncNow() {
    setSyncing(true);
    try {
      await api.contentRepoSync();
      toast.success(t("admin.repoSyncDone"));
      loadRepoStatus();
      loadProjects();
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : t("admin.repoSyncFailed"));
    } finally {
      setSyncing(false);
    }
  }

  /** `selectSlug` is the slug a just-saved project now has -- passed in
   *  because editing a project's name RENAMES its directory, and the
   *  reindex that follows keys rows by slug, so the saved project comes
   *  back with a new id as well as a new slug. Without it the selection
   *  would either point at a row that no longer exists or keep addressing
   *  the old directory in every version/asset call below. Falling back to
   *  the id keeps a plain refresh (or a delete) behaving sensibly. */
  function loadProjects(selectSlug?: string) {
    api.adminListProjects().then((r) => {
      setProjects(r.projects);
      const wanted = restore.current?.project;
      if (wanted) {
        const project = r.projects.find((p) => p.slug === wanted);
        if (project) {
          setSelectedProject(project);
          if (!restore.current?.category) restore.current = null;
          return;
        }
        restore.current = null;
      }
      setSelectedProject((current) => {
        if (!current) return null;
        const wanted = selectSlug ?? current.slug;
        return r.projects.find((p) => p.slug === wanted) ?? r.projects.find((p) => p.id === current.id) ?? null;
      });
    });
  }
  useEffect(loadProjects, []);

  /** An address may name a language this site doesn't have (any more): then
   *  the page opens in the default one instead of as an empty translation
   *  that could never be saved. */
  function knownLanguage(code: string): string {
    return site.languages.includes(code) ? code : site.default_language;
  }

  const categoriesAsked = useRef(0);
  function loadCategories(projectId: number, version: string, selectSlug?: string) {
    // Same reasoning as loadProjects() above: renaming a category moves its
    // directory, so the row it had is gone and the selection has to follow
    // the new slug.
    const asked = ++categoriesAsked.current;
    api.adminListCategories(projectId, version || undefined).then((r) => {
      // A slower answer to an earlier question would bring back an older
      // list, and drop the category that was created and picked since.
      if (asked !== categoriesAsked.current) return;
      setCategories(r.categories);
      const arriving = restore.current;
      if (arriving?.category) {
        restore.current = null;
        const category = r.categories.find((c) => c.slug === arriving.category);
        setSelectedCategory(category ?? null);
        if (category && arriving.page) {
          setEditing({ kind: "page", slug: arriving.page, language: knownLanguage(arriving.lang) });
        }
        return;
      }
      setSelectedCategory((current) => {
        if (!current) return null;
        const wanted = selectSlug ?? current.slug;
        return r.categories.find((c) => c.slug === wanted) ?? r.categories.find((c) => c.id === current.id) ?? null;
      });
    });
  }

  function loadVersions(projectSlug: string) {
    api.adminListVersions(projectSlug).then((data) => {
      setVersions(data);
      setViewing(data.writable);
    });
  }

  useEffect(() => {
    if (selectedProject) loadVersions(selectedProject.slug);
    else {
      setVersions(null);
      setViewing("");
      setShowVersions(false);
    }
  }, [selectedProject]);

  useEffect(() => {
    // Waits for the versions response: loading categories before `viewing`
    // is known would fetch the wrong version's for one round trip.
    if (selectedProject && versions) loadCategories(selectedProject.id, viewing);
    else {
      setCategories([]);
      setSelectedCategory(null);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedProject, versions, viewing]);

  // Only the newest request counts. Two in flight is normal (a click while
  // the restored selection is still loading), and if the older answer came
  // back last it used to win: the list showed the wrong category's pages,
  // or -- `pagesFor` then not matching the selection -- "Loading…" for good.
  const pagesRequest = useRef(0);
  function loadPages(categoryId: number) {
    const request = ++pagesRequest.current;
    api.adminListPages(categoryId).then((r) => {
      if (request !== pagesRequest.current) return;
      setPages(r.pages);
      setPagesFor(categoryId);
    });
  }
  useEffect(() => {
    if (selectedCategory) loadPages(selectedCategory.id);
    else {
      pagesRequest.current++;
      setPages([]);
    }
  }, [selectedCategory]);

  function toggleTheme() {
    const next = isDark ? "light" : "dark";
    applyTheme(next);
    setIsDark(next === "dark");
  }

  async function onLogout() {
    await api.logout();
    await refresh();
  }

  const repoTrouble = needsAttention(repoStatus);
  const [menuOpen, setMenuOpen] = useState(false);
  // A new address closes the phone menu: whatever was picked is now showing.
  useEffect(() => setMenuOpen(false), [location.pathname]);
  const sidebar = (
    <AdminSidebar
      isAdmin={isAdmin}
      canWrite={canWrite}
      canCreate={canWriteSomewhere}
      reviewCount={reviewCount}
      isDark={isDark}
      logoUrl={logoForTheme(site, true)}
      onSearch={() => {
        setMenuOpen(false);
        openPalette();
      }}
      onNewPage={() => {
        setMenuOpen(false);
        startPage();
      }}
      onToggleTheme={toggleTheme}
      onLogout={() => void onLogout()}
    />
  );

  return (
    <div className="admin min-h-screen lg:grid lg:grid-cols-[16rem_minmax(0,1fr)]">
      {paletteOpen && (
        <CommandPalette
          isAdmin={isAdmin}
          canWrite={canWrite}
          canCreate={canWriteSomewhere}
          onClose={() => setPaletteOpen(false)}
          onOpenPage={openReview}
          onNewPage={startPage}
          onToggleTheme={toggleTheme}
        />
      )}
      {starting && (
        <NewPageDialog start={starting} projects={writable} onClose={() => setStarting(null)} onCreate={createPage} />
      )}

      {/* Narrow screens: a bar with the menu, the search and "new page". */}
      <header className="sticky top-0 z-30 flex h-14 items-center gap-1 bg-[var(--deep)] px-2 text-[var(--deep-ink)] lg:hidden">
        <button
          type="button"
          className="grid h-10 w-10 place-items-center rounded-lg hover:bg-[var(--deep-2)]"
          aria-expanded={menuOpen}
          aria-controls="admin-menu"
          aria-label={menuOpen ? t("nav.closeMenu") : t("nav.openMenu")}
          onClick={() => setMenuOpen((v) => !v)}
        >
          {menuOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
        </button>
        <Link to="/admin" className="min-w-0 flex-1 truncate font-bold">
          {site.name}
        </Link>
        <button
          type="button"
          className="grid h-10 w-10 place-items-center rounded-lg hover:bg-[var(--deep-2)]"
          aria-label={t("palette.title")}
          onClick={openPalette}
        >
          <Search className="h-5 w-5" />
        </button>
        {canWriteSomewhere && (
          <button
            type="button"
            className="grid h-10 w-10 place-items-center rounded-lg text-[var(--deep-accent)] hover:bg-[var(--deep-2)]"
            aria-label={t("adminNav.newPage")}
            onClick={() => startPage()}
          >
            <Plus className="h-5 w-5" />
          </button>
        )}
      </header>

        {/* Wide screens: the sidebar, always there. */}
        <aside className="sticky top-0 hidden h-screen lg:block">{sidebar}</aside>
        {/* Narrower: the same as a drawer over the page. */}
        {menuOpen && (
          <div className="fixed inset-0 top-14 z-40 lg:hidden">
            <button
              type="button"
              aria-label={t("nav.closeMenu")}
              className="absolute inset-0 bg-black/50"
              onClick={() => setMenuOpen(false)}
            />
            <div id="admin-menu" className="docs-drawer relative h-full w-72 max-w-[85vw]">
              {sidebar}
            </div>
          </div>
        )}

        <main className="min-w-0 flex-1">
      <div className="mx-auto max-w-7xl px-4 py-6 sm:px-6 lg:px-10 lg:py-9">
        <MaintenanceNotice />
        {isAdmin && <UpdateNotice />}
        {showAccount && (
          <>
            <PageHeader title={t("admin.account")} description={t("settings.account")} />
            <AccountCard />
            <TwoFactorCard />
            <SessionsCard />
            <NotificationsCard />
            <CalendarCard />
          </>
        )}
        {panel === "settings" && <SettingsHome isAdmin={isAdmin} canWrite={canWrite} />}
        {showBranding && <BrandingCard isDark={isDark} />}
        {showTokens && <ApiTokensCard projects={projects} />}
        {showActivity && <ActivityCard />}
        {showLog && <AdminLogCard />}
        {showInsights && (
          <AdminInsightsCard onCreatePage={startPageFromGap} />
        )}
        {showInsights && <PageViewsCard />}
        {showInsights && <SearchStatsCard />}
        {panel === "quality" && <QualityCard onOpenPage={openReview} />}
        {panel === "webhooks" && <WebhooksCard />}
        {panel === "trash" && <TrashCard onRestored={openReview} />}
        {panel === "search-settings" && <SearchSettingsCard />}
        {showDiagnostics && <AdminDiagnosticsCard />}
        {showImport && (
          <ImportCard
            projects={projects}
            onImported={(slug) => {
              toContent();
              setEditing(null);
              setSelectedCategory(null);
              // Straight into the imported project: its drafts are the
              // next thing to look at.
              api.adminListProjects().then((r) => {
                setProjects(r.projects);
                setSelectedProject(r.projects.find((p) => p.slug === slug) ?? null);
              });
            }}
          />
        )}
        {showImport && <RedirectsCard />}
        {showReviews && (
          <ReviewQueueCard
            refreshKey={reviewsKey}
            onOpen={(entry) => {
              openReview(entry);
            }}
          />
        )}
        {showUsers && <AdminUsersCard onSelfChanged={() => void refresh()} />}

        {/* The projects, categories and editor: hidden -- not unmounted --
            while an area is open, so an open editor and its unsaved text are
            exactly as they were when the area is closed again. */}
        {showDashboard && (
          <Dashboard
            projects={projects}
            canWrite={canWrite}
            reviewsKey={reviewsKey}
            onOpen={openReview}
            onNewPage={canWriteSomewhere ? () => startPage() : undefined}
          />
        )}

        <div hidden={!isContent}>
        {/* Said once, at the top, rather than as a disabled tooltip on every
            control that isn't there: a reader who cannot find the Save
            button should learn why from the page, not from hunting. */}
        {!canWriteHere && (
          <p className="mb-4 rounded-lg border border-[var(--border)] bg-[var(--surface-2)] px-3 py-2 text-sm text-[var(--muted)]">
            {t(canWriteSomewhere ? "users.readOnlyProject" : "users.readOnlyNotice")}
          </p>
        )}

        {repoTrouble && <RepoStatusBar status={repoStatus} syncing={syncing} canSync={canWrite} onSync={onSyncNow} />}

        {selectedProject && (
          <div className="mb-3 flex items-start justify-between gap-2">
          <nav aria-label={t("adminNav.breadcrumb")} className="flex min-h-8 min-w-0 flex-1 flex-wrap items-center gap-1 text-sm text-[var(--muted)]">
            <button
              type="button"
              className="hover:text-[var(--ink)]"
              onClick={() => {
                setEditing(null);
                setSelectedCategory(null);
                setSelectedProject(null);
              }}
            >
              {t("adminNav.pages")}
            </button>
            <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
            {selectedCategory ? (
              <button
                type="button"
                className="hover:text-[var(--ink)]"
                onClick={() => {
                  setEditing(null);
                  setSelectedCategory(null);
                }}
              >
                {selectedProject.name}
              </button>
            ) : (
              <span aria-current="page" className="font-medium text-[var(--ink)]">{selectedProject.name}</span>
            )}
            {selectedCategory && (
              <>
                <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
                {editing ? (
                  <button type="button" className="hover:text-[var(--ink)]" onClick={() => setEditing(null)}>
                    {selectedCategory.name}
                  </button>
                ) : (
                  <span aria-current="page" className="font-medium text-[var(--ink)]">{selectedCategory.name}</span>
                )}
              </>
            )}
            {selectedCategory && editing && (
              <>
                <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
                <span aria-current="page" className="max-w-[20rem] truncate font-medium text-[var(--ink)]">
                  {editing.kind === "new"
                    ? t("admin.newPage")
                    : (pages.find((pg) => pg.slug === editing.slug && pg.language === editing.language) ??
                        pages.find((pg) => pg.slug === editing.slug))?.title ?? editing.slug}
                </span>
              </>
            )}
          </nav>
            <VersionsBar
              versions={versions}
              viewing={viewing}
              onView={(v) => {
                setViewing(v);
                setSelectedCategory(null);
                setEditing(null);
              }}
              open={showVersions}
              onToggle={() => setShowVersions((v) => !v)}
              onToggleSnippets={() => setShowSnippets((v) => !v)}
              onToggleReplace={contentReadOnly ? undefined : () => setShowReplace((v) => !v)}
            />
          </div>
        )}
        {editing === null && (
          <h1 className="mb-6 flex items-center gap-3 text-3xl font-bold tracking-tight">
            {(selectedCategory ?? selectedProject)?.icon && <EntityIcon icon={(selectedCategory ?? selectedProject)!.icon} />}
            <span className="min-w-0 truncate">{(selectedCategory ?? selectedProject)?.name ?? t("admin.contentTitle")}</span>
          </h1>
        )}

        {/* No "not connected" gate any more: there is always a content
         *  repository (a local one in the data volume when no remote is
         *  configured), so the editor is always the thing to show. */}
        {/* While a page is open, the project and category columns step
            aside and the editor takes the width; the breadcrumb above
            leads back to them. */}
        <div className={editing !== null ? "grid gap-4" : "grid items-start gap-6 lg:grid-cols-[18rem_minmax(0,1fr)]"}>
          {/* On a phone or tablet the tree and the page list can't sit
              side by side: once a category is picked, its pages take the
              screen and the breadcrumb leads back to the tree. */}
          {editing === null && (
          <div className={`rounded-xl border border-[var(--border)] bg-[var(--surface)] p-3 ${selectedCategory ? "hidden lg:block" : ""}`}>
          <ProjectsPanel
            projects={projects}
            readOnly={!canWrite}
            selected={selectedProject}
            onSelect={(p) => {
              setSelectedProject(p);
              setSelectedCategory(null);
              setEditing(null);
            }}
            onChanged={loadProjects}
          >
            {selectedProject && (
              <CategoriesPanel
                projectId={selectedProject.id}
                projectSlug={selectedProject.slug}
                categories={categories}
                selected={selectedCategory}
                readOnly={contentReadOnly}
                onSelect={(c) => {
                  setSelectedCategory(c);
                  setEditing(null);
                }}
                onChanged={(slug) => loadCategories(selectedProject.id, viewing, slug)}
                onPageMoved={() => {
                  if (selectedCategory) loadPages(selectedCategory.id);
                }}
              />
            )}
          </ProjectsPanel>
          </div>
          )}

          <div className="min-w-0">
            {!selectedProject && (
              <PickPrompt text={t("admin.selectProject")} onNewPage={canWriteSomewhere ? () => startPage() : undefined} />
            )}

            {selectedProject && (
              <>
                {/* Freezing a release and deleting one are both writes, so
                    the card is not offered to a read-only account. The BAR
                    above it stays: which versions exist, and which one is
                    being looked at, is reading. */}
                {showVersions && versions && canWriteHere && (
                  <VersionsCard
                    project={selectedProject}
                    versions={versions}
                    onChanged={() => {
                      loadVersions(selectedProject.slug);
                      setSelectedCategory(null);
                      setEditing(null);
                    }}
                  />
                )}

                {showSnippets && (
                  <SnippetsCard
                    projectSlug={selectedProject.slug}
                    version={viewing}
                    readOnly={readOnly}
                    onClose={() => setShowSnippets(false)}
                  />
                )}

                {showReplace && !contentReadOnly && (
                  <ReplaceCard
                    projectId={selectedProject.id}
                    version={viewing}
                    onClose={() => setShowReplace(false)}
                    onChanged={() => {
                      if (selectedCategory) loadPages(selectedCategory.id);
                      refreshReviews();
                    }}
                  />
                )}

                {frozen && <FrozenNotice projectSlug={selectedProject.slug} version={viewing} />}
                {selectedProject.source && !frozen && (
                  <SyncBanner projectSlug={selectedProject.slug} source={selectedProject.source} />
                )}

                {/* The categories live in the tree on the left now; this is
                    the pages of the one picked, or the page being edited. */}
                <div>
                  <div>
                    {!selectedCategory && (
                      <PickPrompt
                        text={t(categories.length === 0 && !contentReadOnly ? "admin.firstCategory" : "admin.selectCategory")}
                        onNewPage={categories.length > 0 && !contentReadOnly ? () => startPage() : undefined}
                      />
                    )}

                    {selectedCategory && editing === null && (
                      <PagesPanel
                        pages={pages}
                        loading={pagesFor !== selectedCategory.id}
                        readOnly={contentReadOnly}
                        categories={categories}
                        onEdit={setEditing}
                        onChanged={() => loadPages(selectedCategory.id)}
                      />
                    )}

                    {selectedCategory && editing !== null && (
                      <PageEditor
                        target={editing}
                        projectSlug={selectedProject.slug}
                        categoryId={selectedCategory.id}
                        categories={categories}
                        version={viewing}
                        readOnly={contentReadOnly}
                        frozen={frozen || synced}
                        reviewRequired={Boolean(selectedProject.review_required)}
                        onSaved={() => {
                          loadPages(selectedCategory.id);
                          refreshReviews();
                        }}
                        onDone={() => {
                          setEditing(null);
                          loadPages(selectedCategory.id);
                          refreshReviews();
                        }}
                      />
                    )}
                  </div>
                </div>
              </>
            )}
          </div>
        </div>
        {/* Good news goes to the foot of the page: which branch and commit
            this is matters when somebody looks for it, not on every visit.
            Trouble is said at the top. */}
        {!repoTrouble && (
          <div className="mt-10">
            <RepoStatusBar status={repoStatus} syncing={syncing} canSync={canWrite} onSync={onSyncNow} />
          </div>
        )}
        </div>
      </div>
        </main>
    </div>
  );
}

/** The right half of the content view while nothing is picked on the left:
 *  what to do next, and the button that skips the picking. */
function PickPrompt({ text, onNewPage }: { text: string; onNewPage?: () => void }) {
  const { t } = useI18n();
  return (
    <div className="flex flex-col items-center rounded-xl border border-dashed border-[var(--border)] px-6 py-16 text-center">
      <span className="grid h-14 w-14 place-items-center rounded-2xl bg-[var(--accent-soft)] text-[var(--accent)]">
        <FilePlus2 className="h-7 w-7" aria-hidden="true" />
      </span>
      <p className="mt-4 max-w-sm text-[var(--muted)]">{text}</p>
      {onNewPage && (
        <Button className="mt-5" onClick={onNewPage}>
          <Plus className="h-4 w-4" aria-hidden="true" /> {t("adminNav.newPage")}
        </Button>
      )}
    </div>
  );
}
