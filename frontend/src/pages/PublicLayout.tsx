import { useCallback, useState, useSyncExternalStore } from "react";
import { Link, Outlet, useLocation } from "react-router-dom";
import { Languages, LayoutDashboard, LogIn, LogOut, Moon, Search, Sun } from "lucide-react";
import { UiLanguageToggle } from "@/components/UiLanguageToggle";
import { Button } from "@/components/ui/button";
import { useI18n } from "@/lib/i18n";
import { languageName, useContentLang } from "@/lib/lang";
import { useProjectVersion } from "@/lib/version";
import { VersionSwitcher } from "@/components/VersionSwitcher";
import { DocChat } from "@/components/DocChat";
import { EmbedBar, EmbedSource } from "@/components/EmbedBar";
import { QuickSearch, useQuickSearchShortcut } from "@/components/QuickSearch";
import { ShortcutsDialog, useReaderShortcuts } from "@/components/Shortcuts";
import { AnnouncementBar, ProjectSwitcher, SiteFooter } from "@/components/SiteChrome";
import { logoForTheme, markForSite, siteText, useCustomCss, useSite } from "@/lib/site";
import { applyTheme, getPreferredTheme } from "@/lib/theme";
import { api, offlineCopy } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useOnline } from "@/lib/offline";

export function PublicLayout() {
  const { t, lang: uiLang, setLang: setUiLang } = useI18n();
  const { site } = useSite();
  const contentLang = useContentLang();
  const projectVersion = useProjectVersion();
  const [isDark, setIsDark] = useState(getPreferredTheme() === "dark");
  const [quickSearchOpen, setQuickSearchOpen] = useState(false);
  const openQuickSearch = useCallback(() => setQuickSearchOpen(true), []);
  useQuickSearchShortcut(openQuickSearch);
  // Searching from inside a documentation version searches THAT version: the
  // reader is standing in one release's docs, and a hit from another one
  // would move them out of it without saying so. Nothing is narrowed
  // anywhere else.
  const searchScope = projectVersion.info
    ? { project: projectVersion.projectSlug, version: projectVersion.version || projectVersion.info.default }
    : null;
  const isMac = typeof navigator !== "undefined" && /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent);

  // Reads the live state rather than `isDark`, so the "t" shortcut can hold
  // on to one stable function.
  const toggleTheme = useCallback(() => {
    const next = document.documentElement.classList.contains("dark") ? "light" : "dark";
    applyTheme(next);
    setIsDark(next === "dark");
  }, []);
  const [shortcutsOpen, setShortcutsOpen] = useState(false);
  const openShortcuts = useCallback(() => setShortcutsOpen(true), []);
  const closeShortcuts = useCallback(() => setShortcutsOpen(false), []);
  useReaderShortcuts({ onHelp: openShortcuts, onTheme: toggleTheme });

  const logoUrl = logoForTheme(site, isDark);
  const footerText = siteText(site, "footer_text", contentLang.lang);
  useCustomCss(site.custom_css);

  return (
    // flex column so the footer sits at the bottom of a short page instead
    // of floating halfway up it.
    <div className="public-site flex min-h-screen flex-col">
      {/* The first thing a keyboard reaches, and invisible until it does.
          Without it, getting to the text on a documentation page means
          tabbing through the whole sidebar tree -- every category, every page
          in it -- on every single page of the site. */}
      <a
        href="#main"
        // Every visual property sits behind focus:. Applied unconditionally,
        // the padding utilities override sr-only's own `padding: 0` and the
        // link stays on the page as a small coloured sliver -- hidden enough
        // to look like a rendering fault, not hidden enough to be gone.
        className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-0 focus:z-50 focus:rounded-b-lg focus:bg-[var(--accent)] focus:px-4 focus:py-2 focus:text-sm focus:font-medium focus:text-[var(--accent-ink)]"
      >
        {t("nav.skipToContent")}
      </a>
      <QuickSearch
        open={quickSearchOpen}
        onOpenChange={setQuickSearchOpen}
        scope={searchScope}
        onShortcuts={openShortcuts}
      />
      <ShortcutsDialog open={shortcutsOpen} onClose={closeShortcuts} isMac={isMac} />
      <EmbedBar onSearch={openQuickSearch} />
      <AnnouncementBar site={site} />
      <header className="site-header sticky top-0 z-30 border-b border-[var(--border)]">
        <div className="flex h-16 items-center gap-1 px-4 sm:gap-2 lg:px-6">
          <Link to={contentLang.path("/")} className="mr-1 flex min-w-0 items-center gap-2.5 text-lg font-bold tracking-tight">
            {/* alt="" -- the name sits right next to it in text, so a screen
                reader announcing the logo too would just say it twice. */}
            {logoUrl ? (
              <img src={logoUrl} alt="" className="h-8 w-auto max-w-[10rem] shrink-0 object-contain" />
            ) : (
              <img src={markForSite(site)} alt="" className="h-8 w-8 shrink-0 object-contain" />
            )}
            <span className="truncate">{siteText(site, "name", contentLang.lang)}</span>
          </Link>
          <ProjectSwitcher />
          {/* A button that looks like the field it opens: searching happens
              in one place, the quick search, with answers as you type --
              rather than here on Enter and there while typing. */}
          <button
            type="button"
            onClick={openQuickSearch}
            className="site-header-field ml-auto flex h-10 items-center gap-2 rounded-full text-sm text-[var(--muted)] max-sm:w-10 max-sm:shrink-0 max-sm:justify-center sm:mx-auto sm:w-full sm:max-w-md sm:border sm:border-[var(--border)] sm:bg-[var(--bg)] sm:pr-2 sm:pl-4 sm:hover:border-[var(--accent)]"
          >
            <Search className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span className="flex-1 truncate text-left max-sm:sr-only">{t("nav.search")}</span>
            <kbd className="rounded-full border border-[var(--border)] bg-[var(--surface)] px-2 py-0.5 text-[11px] max-md:hidden">
              {isMac ? "⌘K" : "Ctrl K"}
            </kbd>
          </button>
          <Button variant="ghost" size="icon" onClick={toggleTheme} aria-label={t(isDark ? "nav.toLightMode" : "nav.toDarkMode")}>
            {isDark ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
          </Button>
          {/* Two different questions, so two different controls -- and only
              ever one of them at a time. On a multilingual instance the
              switcher picks the CONTENT language (and the interface follows
              it, see lib/lang.tsx); on a single-language one there is no
              content language to pick, so the interface toggle stays
              exactly the control it has always been. */}
          {/* Next to the language switcher, and on the same terms: it
              renders only where there is something to switch. */}
          <VersionSwitcher />
          <AccountControl />
          {contentLang.multilingual ? (
            <ContentLanguageSwitcher />
          ) : (
            <UiLanguageToggle lang={uiLang} onChange={setUiLang} />
          )}
        </div>
      </header>
      {/* No container of its own: the docs views need a wider one than the
          home and search views (a sidebar and a contents column live beside
          the text there), so each view owns its width. */}
      <main id="main" className="flex-1">
        <OfflineNotice />
        <Outlet />
      </main>
      {/* Nothing configured, no footer at all -- an empty bar would be a
          visible change to an instance that never asked for one. */}
      <EmbedSource />
      <SiteFooter site={site} footerText={footerText} />
      {/* Last in the layout and fixed-positioned, so it floats over every
          reading view without any of them having to know about it. Renders
          nothing at all unless the operator configured a model. */}
      <DocChat />
    </div>
  );
}

/**
 * Switches the content language while staying on the same page: the slug is
 * shared by a page's translations, so only the URL's language segment
 * changes and the reader keeps reading where they were. A page that has no
 * version in the language they picked still opens -- with the fallback
 * notice on it (see PublicPage) rather than a 404.
 *
 * A plain row of codes rather than a dropdown: an instance has two or three
 * languages, and a menu to open would be one more click for the one thing a
 * bilingual reader does most often on this header.
 */
function ContentLanguageSwitcher() {
  const { t } = useI18n();
  const { lang, languages } = useContentLang();
  const { pathname, search, hash } = useLocation();

  // Everything after the current language segment is the page itself.
  const rest = pathname.split("/").slice(2).join("/");

  return (
    <div className="flex items-center gap-1" aria-label={t("nav.language")}>
      <Languages className="h-3.5 w-3.5 text-[var(--muted)]" aria-hidden="true" />
      {languages.map((code) => (
        <Link
          key={code}
          to={`/${code}${rest ? `/${rest}` : ""}${search}${hash}`}
          hrefLang={code}
          aria-current={code === lang ? "true" : undefined}
          title={languageName(code, lang)}
          className={
            code === lang
              ? "rounded px-1.5 py-1 text-sm font-medium text-[var(--accent)]"
              : "rounded px-1.5 py-1 text-sm text-[var(--muted)] hover:text-[var(--ink)]"
          }
        >
          {code.toUpperCase()}
        </Link>
      ))}
    </div>
  );
}

/**
 * "Sign in" / "Sign out" for reading private projects (backend
 * services/visibility.py). Offered only when the instance HAS private
 * projects -- a purely public docs site stays without a login button.
 * Signing out reloads the page, so private content goes the moment the
 * session does rather than lingering in what is already on screen.
 */
function AccountControl() {
  const { t } = useI18n();
  const { site } = useSite();
  const { status } = useAuth();
  const { path } = useContentLang();
  const location = useLocation();

  if (status?.authenticated) {
    async function signOut() {
      try {
        await api.logout();
      } finally {
        window.location.reload();
      }
    }
    // Authors land on the public site after signing in, or follow a link
    // to it from the admin area: the way back is offered right here. A
    // reader account has no admin area to go to.
    const author = status.role !== null && status.role !== "reader";
    return (
      <>
        {author && (
          <Button variant="ghost" size="sm" asChild>
            <a href="/admin" aria-label={t("auth.toAdmin")}>
              <LayoutDashboard className="h-4 w-4" />
              <span className="hidden md:inline">{t("auth.toAdmin")}</span>
            </a>
          </Button>
        )}
        <Button
          variant="ghost"
          size="sm"
          onClick={signOut}
          title={t("auth.signedInAs").replace("{name}", status.username ?? "")}
          aria-label={t("auth.signOut")}
        >
          <LogOut className="h-4 w-4" />
          <span className="hidden md:inline">{t("auth.signOut")}</span>
        </Button>
      </>
    );
  }
  if (!site.sign_in || location.pathname.endsWith("/login")) return null;
  const next = encodeURIComponent(location.pathname + location.search);
  return (
    <Button variant="ghost" size="sm" asChild>
      <Link to={path(`/login?next=${next}`)} aria-label={t("auth.signIn")}>
        <LogIn className="h-4 w-4" />
        <span className="hidden md:inline">{t("auth.signIn")}</span>
      </Link>
    </Button>
  );
}

/** Said once, at the top, while the browser has no connection: pages it
 *  kept (public/sw.js) still open; anything else will not. */
function OfflineNotice() {
  const online = useOnline();
  const { t, lang } = useI18n();
  const date = new Date(useSyncExternalStore(offlineCopy.subscribe, offlineCopy.date));
  if (online) return null;
  return (
    <p role="status" className="border-b border-[var(--border)] bg-[var(--surface-2)] px-4 py-2 text-center text-sm text-[var(--muted)]">
      {t("offline.banner")}
      {!Number.isNaN(date.getTime()) &&
        ` ${t("offline.copy").replace("{date}", date.toLocaleString(lang, { dateStyle: "medium", timeStyle: "short" }))}`}
    </p>
  );
}
