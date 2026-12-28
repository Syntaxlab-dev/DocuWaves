import { NavLink, useLocation } from "react-router-dom";
import { ChevronRight, Settings } from "lucide-react";
import { useI18n } from "@/lib/i18n";
import { panelFromPath, useAreas, type Area } from "@/pages/admin/areas";
import { cn } from "@/lib/utils";

/** Six entries instead of twelve: the daily work, and one door to the
 *  settings. While a settings area is open its neighbours are listed under
 *  that door, so going from one to the next takes no detour. */
export function AdminNav({
  isAdmin,
  canWrite,
  reviewCount,
}: {
  isAdmin: boolean;
  canWrite: boolean;
  reviewCount: number;
}) {
  const { t } = useI18n();
  const { pathname } = useLocation();
  const { work, settings } = useAreas(isAdmin, canWrite);
  const panel = panelFromPath(pathname);
  const settingsAreas = settings.flatMap((group) => group.areas);
  const inSettings = panel === "settings" || settingsAreas.some((a) => a.panel === panel);

  return (
    <nav aria-label={t("adminNav.label")}>
      <ul className="space-y-0.5">
        {work.map((area) => (
          <li key={area.to}>
            <Item area={area} badge={area.panel === "reviews" ? reviewCount : 0} />
          </li>
        ))}
        <li>
          <Item area={{ panel: "settings", to: "/admin/settings", label: t("adminNav.settingsAll"), icon: Settings }}>
            <ChevronRight
              className={cn("ml-auto h-4 w-4 opacity-70 transition-transform", inSettings && "rotate-90")}
              aria-hidden="true"
            />
          </Item>
          {inSettings && (
            <ul className="mt-0.5 ml-5 space-y-0.5 border-l border-[var(--deep-border)] pl-2">
              {settingsAreas.map((area) => (
                <li key={area.to}>
                  <Item area={area} small />
                </li>
              ))}
            </ul>
          )}
        </li>
      </ul>
    </nav>
  );
}

function Item({
  area,
  badge = 0,
  small = false,
  children,
}: {
  area: Area;
  badge?: number;
  small?: boolean;
  children?: React.ReactNode;
}) {
  return (
    <NavLink
      to={area.to}
      end={area.to === "/admin"}
      className={({ isActive }) =>
        cn(
          "flex items-center gap-3 rounded-lg px-3 text-[0.9375rem] transition-colors",
          small ? "py-1.5 text-sm" : "py-2",
          isActive
            ? "bg-[var(--deep-2)] font-semibold text-[var(--deep-ink)]"
            : "text-[var(--deep-muted)] hover:bg-[var(--deep-2)] hover:text-[var(--deep-ink)]",
        )
      }
    >
      {!small && <area.icon className="h-[1.125rem] w-[1.125rem] shrink-0" />}
      <span className="truncate">{area.label}</span>
      {badge > 0 && (
        // Kept out of the link's name ("Approvals", not "Approvals 3"); the
        // count is said in the title.
        <span
          aria-hidden="true"
          title={String(badge)}
          className="ml-auto rounded-full bg-[var(--deep-accent)] px-2 text-xs font-bold leading-5 text-[var(--deep-base)]"
        >
          {badge}
        </span>
      )}
      {children}
    </NavLink>
  );
}
