import { useEffect, useId, useMemo, useRef, useState, type ComponentType, type KeyboardEvent } from "react";
import { useNavigate } from "react-router-dom";
import { ExternalLink, FileText, Moon, PencilLine, Plus, Search } from "lucide-react";
import { api, type FoundPage } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { useAreas } from "@/pages/admin/areas";
import { StatusChip } from "@/pages/admin/PagesPanel";

interface Row {
  key: string;
  group: string;
  title: string;
  sub?: string;
  icon: ComponentType<{ className?: string }>;
  published?: boolean;
  run: () => void;
}

const DEBOUNCE_MS = 120;

/**
 * One field that reaches everything in the admin: any page by its title
 * (drafts too), every area, and the few actions wanted from anywhere.
 * Opened by the button in the sidebar or Ctrl/⌘+K -- except while writing,
 * where that shortcut has always inserted a link (see useCommandPalette).
 */
export function CommandPalette({
  isAdmin,
  canWrite,
  canCreate,
  onClose,
  onOpenPage,
  onNewPage,
  onToggleTheme,
}: {
  isAdmin: boolean;
  canWrite: boolean;
  canCreate: boolean;
  onClose: () => void;
  onOpenPage: (page: FoundPage) => void;
  onNewPage: (title: string) => void;
  onToggleTheme: () => void;
}) {
  const { t } = useI18n();
  const navigate = useNavigate();
  const { work, settings } = useAreas(isAdmin, canWrite);
  const [query, setQuery] = useState("");
  const [pages, setPages] = useState<FoundPage[]>([]);
  const [loading, setLoading] = useState(false);
  const [active, setActive] = useState(0);
  const list = useRef<HTMLUListElement>(null);
  const listId = useId();
  const q = query.trim();

  useEffect(() => {
    if (q.length < 2) {
      setPages([]);
      setLoading(false);
      return;
    }
    let live = true;
    setLoading(true);
    const timer = window.setTimeout(() => {
      api
        .adminFindPages(q)
        .then((r) => live && setPages(r.pages))
        .catch(() => live && setPages([]))
        .finally(() => live && setLoading(false));
    }, DEBOUNCE_MS);
    return () => {
      live = false;
      window.clearTimeout(timer);
    };
  }, [q]);

  const rows: Row[] = useMemo(() => {
    const words = q.toLocaleLowerCase().split(/\s+/).filter(Boolean);
    const fits = (...texts: (string | undefined)[]) => {
      const text = texts.join(" ").toLocaleLowerCase();
      return words.every((word) => text.includes(word));
    };
    const actions: Row[] = [
      ...(canCreate
        ? [
            {
              key: "new",
              group: t("palette.actions"),
              title: t("adminNav.newPage"),
              icon: Plus,
              run: () => onNewPage(""),
            },
          ]
        : []),
      {
        key: "site",
        group: t("palette.actions"),
        title: t("adminNav.site"),
        icon: ExternalLink,
        run: () => navigate("/"),
      },
      { key: "theme", group: t("palette.actions"), title: t("palette.theme"), icon: Moon, run: onToggleTheme },
    ];
    const areas: Row[] = [...work, ...settings.flatMap((group) => group.areas)].map((area) => ({
      key: area.to,
      group: t("palette.go"),
      title: area.label,
      sub: area.hint,
      icon: area.icon,
      run: () => navigate(area.to),
    }));
    return [
      ...pages.map((page) => ({
        key: `page:${page.page_id}`,
        group: t("palette.pages"),
        title: page.title,
        sub: `${page.project_name} › ${page.category_name}${page.language ? ` · ${page.language.toUpperCase()}` : ""}`,
        icon: FileText,
        published: page.published,
        run: () => onOpenPage(page),
      })),
      ...actions.filter((row) => fits(row.title)),
      ...areas.filter((row) => fits(row.title, row.sub)),
      // Nothing by that name yet: writing it is the obvious next step.
      ...(canCreate && q.length >= 2 && !loading && pages.length === 0
        ? [
            {
              key: "create",
              group: t("palette.actions"),
              title: `${t("adminNav.newPage")}: „${q}“`,
              icon: PencilLine,
              run: () => onNewPage(q.charAt(0).toUpperCase() + q.slice(1)),
            },
          ]
        : []),
    ];
  }, [q, pages, loading, work, settings, canCreate, t, navigate, onNewPage, onOpenPage, onToggleTheme]);

  useEffect(() => setActive(0), [q, pages]);
  useEffect(() => {
    list.current?.querySelector('[aria-selected="true"]')?.scrollIntoView({ block: "nearest" });
  }, [active]);

  function choose(row: Row | undefined) {
    if (!row) return;
    onClose();
    row.run();
  }

  function onKeyDown(e: KeyboardEvent) {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      if (rows.length) setActive((i) => (i + (e.key === "ArrowDown" ? 1 : -1) + rows.length) % rows.length);
    } else if (e.key === "Enter") {
      e.preventDefault();
      choose(rows[active]);
    } else if (e.key === "Escape") {
      e.preventDefault();
      e.stopPropagation();
      onClose();
    }
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center bg-[rgb(6_13_26/0.55)] px-4 pt-[12vh]"
      onMouseDown={(e) => e.target === e.currentTarget && onClose()}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-label={t("palette.title")}
        className="pop-in w-full max-w-2xl overflow-hidden rounded-2xl border border-[var(--border)] bg-[var(--surface)] shadow-[var(--shadow-pop)]"
      >
        <div className="flex items-center gap-3 border-b border-[var(--border)] px-5">
          <Search className="h-5 w-5 shrink-0 text-[var(--muted)]" aria-hidden="true" />
          <input
            autoFocus
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={onKeyDown}
            placeholder={t("palette.placeholder")}
            aria-label={t("palette.placeholder")}
            className="h-14 flex-1 bg-transparent text-base outline-none placeholder:text-[var(--muted)]"
            role="combobox"
            aria-expanded={rows.length > 0}
            aria-controls={listId}
            aria-activedescendant={rows[active] ? `${listId}-${active}` : undefined}
            aria-autocomplete="list"
          />
        </div>
        <ul ref={list} id={listId} role="listbox" aria-label={t("palette.title")} className="max-h-[52vh] overflow-y-auto p-2">
          {rows.map((row, index) => (
            <li
              key={row.key}
              id={`${listId}-${index}`}
              role="option"
              aria-selected={index === active}
              onMouseMove={() => setActive(index)}
              onClick={() => choose(row)}
              className="cursor-pointer"
            >
              {row.group !== rows[index - 1]?.group && (
                <span aria-hidden="true" className="block px-3 pt-3 pb-1 text-xs font-semibold text-[var(--muted)]">
                  {row.group}
                </span>
              )}
              <span
                className={`flex items-center gap-3 rounded-lg px-3 py-2 ${index === active ? "bg-[var(--accent-soft)]" : ""}`}
              >
                <row.icon className="h-4 w-4 shrink-0 text-[var(--muted)]" />
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-sm font-medium">{row.title}</span>
                  {row.sub && <span className="block truncate text-xs text-[var(--muted)]">{row.sub}</span>}
                </span>
                {row.published !== undefined && <StatusChip published={row.published} />}
              </span>
            </li>
          ))}
        </ul>
        {rows.length === 0 && !loading && (
          <p className="px-5 pb-6 text-center text-sm text-[var(--muted)]">{t("palette.none")}</p>
        )}
        <p className="border-t border-[var(--border)] px-5 py-2.5 text-xs text-[var(--muted)]">{t("palette.hint")}</p>
      </div>
    </div>
  );
}

/** Ctrl/⌘+K opens the palette, unless the author is writing: in the editor
 *  the same keys insert a link, and that habit is older. */
export function useCommandPaletteShortcut(onOpen: () => void) {
  useEffect(() => {
    function onKey(e: globalThis.KeyboardEvent) {
      if (!(e.metaKey || e.ctrlKey) || e.altKey || e.shiftKey || e.key.toLowerCase() !== "k") return;
      const target = e.target as HTMLElement | null;
      if (e.defaultPrevented || target?.isContentEditable || target?.tagName === "TEXTAREA") return;
      if (document.querySelector('[aria-modal="true"], dialog[open]')) return;
      e.preventDefault();
      onOpen();
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onOpen]);
}
