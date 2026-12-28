import { useEffect } from "react";
import { Minimize2 } from "lucide-react";
import { setFocusMode, useFocusMode } from "@/lib/focusMode";
import { useI18n } from "@/lib/i18n";
import { isTyping } from "@/components/Shortcuts";

/** The way out of focus mode, and "f" for both ways. */
export function FocusMode() {
  const { t } = useI18n();
  const on = useFocusMode();
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.metaKey || e.ctrlKey || e.altKey || isTyping(e.target)) return;
      // Whatever lies over the page takes the keyboard first.
      if (document.querySelector('[aria-modal="true"], dialog[open]')) return;
      const focused = document.documentElement.hasAttribute("data-focus");
      if (e.key === "f") setFocusMode(!focused);
      else if (e.key === "Escape" && focused) setFocusMode(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);
  // Leaving the page for a view without this button must not leave the
  // reader without the menu as well.
  useEffect(() => () => setFocusMode(false), []);
  if (!on) return null;
  return (
    <button
      type="button"
      onClick={() => setFocusMode(false)}
      className="reader-chrome fixed top-3 right-3 z-40 flex items-center gap-2 rounded-full border border-[var(--border)] bg-[var(--surface)] px-3 py-1.5 text-sm text-[var(--muted)] shadow hover:text-[var(--ink)]"
    >
      <Minimize2 className="h-4 w-4" aria-hidden="true" />
      {t("focus.leave")}
    </button>
  );
}
