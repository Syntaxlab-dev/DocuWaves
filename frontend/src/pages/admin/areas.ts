import type { ComponentType } from "react";
import {
  Activity,
  BarChart3,
  CircleCheckBig,
  Download,
  FileText,
  KeyRound,
  LayoutDashboard,
  Palette,
  Search,
  ScrollText,
  Send,
  SpellCheck,
  Stethoscope,
  Trash2,
  UserRound,
  Users,
} from "lucide-react";
import { useI18n } from "@/lib/i18n";

/** The admin's areas. Each has its own address under /admin/, so a link to
 *  one can be shared and the browser's Back button goes where you were. The
 *  dashboard is /admin itself, the content (projects, categories, the
 *  editor) /admin/content, and the list of all settings /admin/settings. */
export const ADMIN_PANELS = [
  "reviews",
  "import",
  "trash",
  "insights",
  "quality",
  "users",
  "activity",
  "branding",
  // Not "search": /admin/search would be the search in a language "admin".
  "search-settings",
  "tokens",
  "account",
  "diagnostics",
  "log",
  "webhooks",
  "settings",
] as const;
export type AdminPanel = (typeof ADMIN_PANELS)[number];

export function panelFromPath(pathname: string): AdminPanel | null {
  const segment = pathname.replace(/^\/admin\/?/, "").split("/")[0];
  return (ADMIN_PANELS as readonly string[]).includes(segment) ? (segment as AdminPanel) : null;
}

export interface Area {
  /** The panel in the address, or "" for the overview and the content. */
  panel: AdminPanel | "";
  to: string;
  label: string;
  hint?: string;
  icon: ComponentType<{ className?: string }>;
}

export interface SettingsGroup {
  label: string;
  areas: Area[];
}

/**
 * Every area this account may open, in the two halves the navigation shows:
 * the daily work, always in sight, and the settings, which are looked for
 * now and then and need a line saying what they are more than they need to
 * be one click closer. One list for the sidebar, the settings page and the
 * command palette, so an area added here appears in all three.
 *
 * Administrator areas are left out for everybody else -- the API refuses
 * them anyway, so offering them would be offering a 403.
 */
export function useAreas(isAdmin: boolean, canWrite: boolean): { work: Area[]; settings: SettingsGroup[] } {
  const { t } = useI18n();
  const area = (panel: AdminPanel, label: string, icon: Area["icon"], hint?: string): Area => ({
    panel,
    to: `/admin/${panel}`,
    label,
    icon,
    hint,
  });
  const work: Area[] = [
    { panel: "", to: "/admin", label: t("adminNav.overview"), icon: LayoutDashboard },
    { panel: "", to: "/admin/content", label: t("adminNav.pages"), icon: FileText },
    area("reviews", t("review.queueButton"), CircleCheckBig),
    area("insights", t("admin.insights"), BarChart3),
    area("quality", t("quality.title"), SpellCheck),
    area("activity", t("activity.title"), Activity),
  ];
  const settings: SettingsGroup[] = [
    {
      label: t("settings.groupLook"),
      areas: [
        ...(isAdmin ? [area("branding", t("admin.branding"), Palette, t("settings.branding"))] : []),
        ...(canWrite ? [area("search-settings", t("searchSettings.title"), Search, t("settings.search"))] : []),
        ...(canWrite ? [area("import", t("import.title"), Download, t("settings.import"))] : []),
        ...(canWrite ? [area("trash", t("trash.title"), Trash2, t("settings.trash"))] : []),
      ],
    },
    {
      label: t("settings.groupPeople"),
      areas: [
        area("account", t("admin.account"), UserRound, t("settings.account")),
        ...(isAdmin
          ? [
              area("users", t("users.title"), Users, t("settings.users")),
              area("tokens", t("admin.tokens"), KeyRound, t("settings.tokens")),
            ]
          : []),
      ],
    },
    {
      label: t("settings.groupSystem"),
      areas: isAdmin
        ? [
            area("diagnostics", t("diag.title"), Stethoscope, t("settings.diagnostics")),
            area("webhooks", t("webhooks.title"), Send, t("settings.webhooks")),
            area("log", t("adminLog.title"), ScrollText, t("settings.log")),
          ]
        : [],
    },
  ];
  return { work, settings: settings.filter((group) => group.areas.length > 0) };
}
