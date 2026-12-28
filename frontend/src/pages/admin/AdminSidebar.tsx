import { Link } from "react-router-dom";
import { ExternalLink, LogOut, Moon, Plus, Search, Sun } from "lucide-react";
import { UiLanguageToggle } from "@/components/UiLanguageToggle";
import { useAuth } from "@/lib/auth";
import { useI18n } from "@/lib/i18n";
import { markForSite, useSite } from "@/lib/site";
import { AdminNav } from "@/pages/admin/AdminNav";

const isMac = typeof navigator !== "undefined" && /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent);

/** The admin's one frame of controls: whose site this is, the two things
 *  wanted from anywhere (find something, write something), the areas, and
 *  at the foot what concerns the person rather than the documentation. */
export function AdminSidebar({
  isAdmin,
  canWrite,
  canCreate,
  reviewCount,
  isDark,
  logoUrl,
  onSearch,
  onNewPage,
  onToggleTheme,
  onLogout,
}: {
  isAdmin: boolean;
  canWrite: boolean;
  canCreate: boolean;
  reviewCount: number;
  isDark: boolean;
  /** The logo made for dark backgrounds, if there is one. */
  logoUrl: string | null;
  onSearch: () => void;
  onNewPage: () => void;
  onToggleTheme: () => void;
  onLogout: () => void;
}) {
  const { t, lang, setLang } = useI18n();
  const { site } = useSite();
  const { status } = useAuth();
  const username = status?.username ?? "";
  const iconButton =
    "grid h-9 w-9 place-items-center rounded-lg text-[var(--deep-muted)] hover:bg-[var(--deep-2)] hover:text-[var(--deep-ink)]";

  return (
    <div className="admin-sidebar flex h-full flex-col bg-[var(--deep)] text-[var(--deep-ink)]">
      <Link to="/admin" className="flex items-center gap-3 px-5 pt-5 pb-4">
        <img src={logoUrl ?? markForSite(site)} alt="" className="h-8 w-auto max-w-[6rem] shrink-0 object-contain" />
        <span className="truncate text-lg font-bold tracking-tight">{site.name}</span>
      </Link>

      <div className="space-y-2 px-3 pb-4">
        <button
          type="button"
          onClick={onSearch}
          className="flex h-10 w-full items-center gap-2.5 rounded-lg border border-[var(--deep-border)] px-3 text-sm text-[var(--deep-muted)] hover:border-[var(--deep-muted)] hover:text-[var(--deep-ink)]"
        >
          <Search className="h-4 w-4 shrink-0" aria-hidden="true" />
          <span className="truncate">{t("adminNav.search")}</span>
          <kbd className="shrink-0 whitespace-nowrap ml-auto text-[11px]">{isMac ? "⌘K" : "Ctrl K"}</kbd>
        </button>
        {canCreate && (
          <button
            type="button"
            onClick={onNewPage}
            className="flex h-10 w-full items-center justify-center gap-2 rounded-lg bg-[var(--deep-accent)] px-3 text-sm font-bold text-[var(--deep-base)] hover:brightness-110"
          >
            <Plus className="h-4 w-4" aria-hidden="true" />
            {t("adminNav.newPage")}
          </button>
        )}
      </div>

      <div className="min-h-0 flex-1 overflow-y-auto px-3 pb-4">
        <AdminNav isAdmin={isAdmin} canWrite={canWrite} reviewCount={reviewCount} />
      </div>

      <div className="border-t border-[var(--deep-border)] p-3">
        <Link
          to="/"
          className="flex items-center gap-3 rounded-lg px-3 py-2 text-[0.9375rem] text-[var(--deep-muted)] hover:bg-[var(--deep-2)] hover:text-[var(--deep-ink)]"
        >
          <ExternalLink className="h-[1.125rem] w-[1.125rem] shrink-0" aria-hidden="true" />
          {t("adminNav.site")}
        </Link>
        <Link
          to="/admin/account"
          title={t("admin.account")}
          className="flex items-center gap-3 rounded-lg px-3 py-2 hover:bg-[var(--deep-2)]"
        >
          <span
            aria-hidden="true"
            className="-ml-1 grid h-7 w-7 shrink-0 place-items-center rounded-full bg-[var(--deep-border)] text-xs font-bold uppercase"
          >
            {username.charAt(0)}
          </span>
          <span className="truncate text-[0.9375rem]">{username}</span>
        </Link>
        <div className="mt-1 flex items-center justify-between px-1">
          <UiLanguageToggle lang={lang} onChange={setLang} />
          <span className="flex">
            <button
              type="button"
              onClick={onToggleTheme}
              className={iconButton}
              aria-label={t(isDark ? "nav.toLightMode" : "nav.toDarkMode")}
              title={t(isDark ? "nav.toLightMode" : "nav.toDarkMode")}
            >
              {isDark ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>
            <button type="button" onClick={onLogout} className={iconButton} aria-label={t("nav.logout")} title={t("nav.logout")}>
              <LogOut className="h-4 w-4" />
            </button>
          </span>
        </div>
      </div>
    </div>
  );
}
